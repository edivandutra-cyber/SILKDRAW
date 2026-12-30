#define INITGUID
// SilkDrawThumb.dll - provedor de miniaturas do Windows Explorer para .sdr.
//
// Le a miniatura PNG embutida no proprio arquivo .sdr (campo "thumbnail",
// base64). Para arquivos antigos sem miniatura embutida, chama
// "SilkDraw.exe --make-thumbnail" para gerar a imagem e devolve um HBITMAP
// ao Shell (IThumbnailProvider), igual ao thumbnailer do Linux.

#include <windows.h>
#include <objidl.h>
#include <shlwapi.h>
#include <shobjidl.h>
#include <propsys.h>
#include <thumbcache.h>
#include <gdiplus.h>
#include <vector>
#include <string>
#include <algorithm>
#include <cmath>
#include <new>

static HMODULE g_module = nullptr;
static LONG g_serverLocks = 0;
static LONG g_objectCount = 0;
static ULONG_PTR g_gdiToken = 0;
static INIT_ONCE g_gdiOnce = INIT_ONCE_STATIC_INIT;

static const wchar_t *kClsidStr =
    L"{A9D4F2C1-7B3E-4C6A-9F2D-1B8E5C3D7A42}";

static BOOL CALLBACK InitGdiplusOnce(PINIT_ONCE, PVOID, PVOID *) {
    Gdiplus::GdiplusStartupInput input;
    return Gdiplus::GdiplusStartup(&g_gdiToken, &input, nullptr) ==
                   Gdiplus::Ok
               ? TRUE
               : FALSE;
}

static void EnsureGdiplus() {
    InitOnceExecuteOnce(&g_gdiOnce, InitGdiplusOnce, nullptr, nullptr);
}

static bool ReadFileBytes(const wchar_t *path, size_t maxBytes,
                          std::vector<BYTE> &out) {
    out.clear();
    HANDLE file = CreateFileW(
        path, GENERIC_READ,
        FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr,
        OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (file == INVALID_HANDLE_VALUE) return false;
    LARGE_INTEGER size = {};
    if (GetFileSizeEx(file, &size) && size.QuadPart > 0) {
        size_t want = static_cast<size_t>(size.QuadPart);
        if (maxBytes && want > maxBytes) want = maxBytes;
        out.reserve(want);
        BYTE buffer[65536];
        size_t remaining = want;
        while (remaining > 0) {
            DWORD chunk = static_cast<DWORD>(
                remaining < sizeof(buffer) ? remaining : sizeof(buffer));
            DWORD read = 0;
            if (!ReadFile(file, buffer, chunk, &read, nullptr) || read == 0)
                break;
            out.insert(out.end(), buffer, buffer + read);
            remaining -= read;
        }
    }
    CloseHandle(file);
    return !out.empty();
}

static bool ReadStreamPrefix(IStream *stream, size_t maxBytes,
                             std::vector<BYTE> &out) {
    out.clear();
    if (!stream) return false;
    LARGE_INTEGER zero = {};
    stream->Seek(zero, STREAM_SEEK_SET, nullptr);
    BYTE buffer[65536];
    while (out.size() < maxBytes) {
        DWORD want = static_cast<DWORD>(
            std::min<size_t>(sizeof(buffer), maxBytes - out.size()));
        DWORD read = 0;
        HRESULT hr = stream->Read(buffer, want, &read);
        if (FAILED(hr) || read == 0) break;
        out.insert(out.end(), buffer, buffer + read);
    }
    return !out.empty();
}

static bool CopyStreamToFile(IStream *stream, const wchar_t *path,
                             size_t maxBytes) {
    if (!stream) return false;
    LARGE_INTEGER zero = {};
    stream->Seek(zero, STREAM_SEEK_SET, nullptr);
    HANDLE file = CreateFileW(path, GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS,
                             FILE_ATTRIBUTE_NORMAL, nullptr);
    if (file == INVALID_HANDLE_VALUE) return false;
    bool ok = true;
    size_t total = 0;
    BYTE buffer[65536];
    while (true) {
        DWORD read = 0;
        HRESULT hr = stream->Read(buffer, sizeof(buffer), &read);
        if (FAILED(hr) || read == 0) break;
        total += read;
        if (total > maxBytes) {
            ok = false;
            break;
        }
        DWORD written = 0;
        if (!WriteFile(file, buffer, read, &written, nullptr) ||
            written != read) {
            ok = false;
            break;
        }
    }
    CloseHandle(file);
    if (!ok) DeleteFileW(path);
    return ok && total > 0;
}

static int Base64Value(unsigned char c) {
    if (c >= 'A' && c <= 'Z') return c - 'A';
    if (c >= 'a' && c <= 'z') return c - 'a' + 26;
    if (c >= '0' && c <= '9') return c - '0' + 52;
    if (c == '+') return 62;
    if (c == '/') return 63;
    return -1;
}

static bool DecodeBase64(const char *data, size_t length,
                         std::vector<BYTE> &out) {
    out.clear();
    int value = 0;
    int bits = -8;
    for (size_t i = 0; i < length; ++i) {
        unsigned char c = static_cast<unsigned char>(data[i]);
        if (c == '=') break;
        if (c == '\r' || c == '\n' || c == ' ' || c == '\t') continue;
        int digit = Base64Value(c);
        if (digit < 0) return false;
        value = (value << 6) | digit;
        bits += 6;
        if (bits >= 0) {
            out.push_back(static_cast<BYTE>((value >> bits) & 0xFF));
            bits -= 8;
        }
    }
    return !out.empty();
}

static bool ExtractEmbeddedThumbnail(const std::vector<BYTE> &jsonPrefix,
                                     std::vector<BYTE> &png) {
    static const char key[] = "\"thumbnail\"";
    const size_t keyLen = sizeof(key) - 1;
    if (jsonPrefix.size() <= keyLen + 4) return false;
    const char *begin = reinterpret_cast<const char *>(jsonPrefix.data());
    const char *end = begin + jsonPrefix.size();
    const char *found = std::search(begin, end, key, key + keyLen);
    if (found == end) return false;
    const char *p = found + keyLen;
    while (p < end && (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n'))
        ++p;
    if (p >= end || *p != ':') return false;
    ++p;
    while (p < end && (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n'))
        ++p;
    if (p >= end || *p != '"') return false;
    ++p;
    const char *start = p;
    while (p < end && *p != '"') ++p;
    if (p >= end) return false;
    return DecodeBase64(start, static_cast<size_t>(p - start), png);
}

static std::wstring ModuleDirectory() {
    wchar_t path[MAX_PATH * 4];
    DWORD len = GetModuleFileNameW(g_module, path, MAX_PATH * 4);
    if (len == 0 || len >= MAX_PATH * 4) return std::wstring();
    std::wstring result(path, len);
    size_t slash = result.find_last_of(L"\\/");
    if (slash == std::wstring::npos) return std::wstring();
    return result.substr(0, slash);
}

static bool RenderViaCli(const std::wstring &sourcePath,
                         std::vector<BYTE> &png) {
    std::wstring exePath = ModuleDirectory() + L"\\SilkDraw.exe";
    if (GetFileAttributesW(exePath.c_str()) == INVALID_FILE_ATTRIBUTES)
        return false;
    wchar_t tempDir[MAX_PATH + 1];
    DWORD dirLen = GetTempPathW(MAX_PATH, tempDir);
    if (dirLen == 0 || dirLen > MAX_PATH) return false;
    wchar_t tempFile[MAX_PATH + 1];
    if (GetTempFileNameW(tempDir, L"slk", 0, tempFile) == 0) return false;

    std::wstring cmd = L"\"" + exePath + L"\" --make-thumbnail \"" +
                       sourcePath + L"\" \"" + tempFile + L"\" 256";
    STARTUPINFOW startup = {};
    startup.cb = sizeof(startup);
    PROCESS_INFORMATION process = {};
    BOOL created = CreateProcessW(
        exePath.c_str(), &cmd[0], nullptr, nullptr, FALSE, CREATE_NO_WINDOW,
        nullptr, nullptr, &startup, &process);
    bool success = false;
    if (created) {
        DWORD wait = WaitForSingleObject(process.hProcess, 20000);
        DWORD exitCode = 1;
        if (wait == WAIT_OBJECT_0) GetExitCodeProcess(process.hProcess, &exitCode);
        CloseHandle(process.hThread);
        CloseHandle(process.hProcess);
        if (wait == WAIT_OBJECT_0 && exitCode == 0) {
            success = ReadFileBytes(tempFile, 32 * 1024 * 1024, png) &&
                      !png.empty();
        }
    }
    DeleteFileW(tempFile);
    return success;
}

static bool PngToHBitmap(const std::vector<BYTE> &png, UINT cx,
                         HBITMAP *phbmp) {
    if (!phbmp || png.empty()) return false;
    *phbmp = nullptr;
    EnsureGdiplus();
    IStream *stream = SHCreateMemStream(
        png.data(), static_cast<UINT>(png.size()));
    if (!stream) return false;
    Gdiplus::Bitmap source(stream, FALSE);
    bool ok = false;
    if (source.GetLastStatus() == Gdiplus::Ok) {
        UINT sw = source.GetWidth();
        UINT sh = source.GetHeight();
        if (sw > 0 && sh > 0) {
            UINT wanted = cx > 0 ? cx : 256;
            double scale = static_cast<double>(wanted) /
                           static_cast<double>(std::max(sw, sh));
            if (scale > 1.0) scale = 1.0;
            if (scale <= 0.0) scale = 1.0;
            int tw = std::max(1, static_cast<int>(std::lround(sw * scale)));
            int th = std::max(1, static_cast<int>(std::lround(sh * scale)));
            if (tw > 4096) tw = 4096;
            if (th > 4096) th = 4096;
            BITMAPINFO bmi = {};
            bmi.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
            bmi.bmiHeader.biWidth = tw;
            bmi.bmiHeader.biHeight = -th;
            bmi.bmiHeader.biPlanes = 1;
            bmi.bmiHeader.biBitCount = 32;
            bmi.bmiHeader.biCompression = BI_RGB;
            void *bits = nullptr;
            HBITMAP bitmap = CreateDIBSection(
                nullptr, &bmi, DIB_RGB_COLORS, &bits, nullptr, 0);
            if (bitmap && bits) {
                {
                    Gdiplus::Bitmap canvas(
                        tw, th, tw * 4, PixelFormat32bppPARGB,
                        static_cast<BYTE *>(bits));
                    Gdiplus::Graphics graphics(&canvas);
                    graphics.SetCompositingMode(
                        Gdiplus::CompositingModeSourceOver);
                    graphics.SetInterpolationMode(
                        Gdiplus::InterpolationModeHighQualityBicubic);
                    graphics.SetPixelOffsetMode(
                        Gdiplus::PixelOffsetModeHighQuality);
                    graphics.Clear(Gdiplus::Color(255, 255, 255, 255));
                    graphics.DrawImage(&source, 0, 0, tw, th);
                    graphics.Flush();
                }
                *phbmp = bitmap;
                ok = true;
            } else if (bitmap) {
                DeleteObject(bitmap);
            }
        }
    }
    stream->Release();
    return ok;
}

class ThumbProvider : public IThumbnailProvider,
                      public IInitializeWithFile,
                      public IInitializeWithStream,
                      public IInitializeWithItem {
public:
    ThumbProvider() : m_refs(1), m_stream(nullptr) {
        InterlockedIncrement(&g_objectCount);
    }

    ~ThumbProvider() {
        if (m_stream) m_stream->Release();
        InterlockedDecrement(&g_objectCount);
    }

    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID riid,
                                             void **ppv) override {
        if (!ppv) return E_POINTER;
        *ppv = nullptr;
        if (IsEqualIID(riid, IID_IUnknown) ||
            IsEqualIID(riid, IID_IThumbnailProvider)) {
            *ppv = static_cast<IThumbnailProvider *>(this);
            AddRef();
            return S_OK;
        }
        if (IsEqualIID(riid, IID_IInitializeWithFile)) {
            *ppv = static_cast<IInitializeWithFile *>(this);
            AddRef();
            return S_OK;
        }
        if (IsEqualIID(riid, IID_IInitializeWithStream)) {
            *ppv = static_cast<IInitializeWithStream *>(this);
            AddRef();
            return S_OK;
        }
        if (IsEqualIID(riid, IID_IInitializeWithItem)) {
            *ppv = static_cast<IInitializeWithItem *>(this);
            AddRef();
            return S_OK;
        }
        return E_NOINTERFACE;
    }

    ULONG STDMETHODCALLTYPE AddRef() override {
        return static_cast<ULONG>(InterlockedIncrement(&m_refs));
    }

    ULONG STDMETHODCALLTYPE Release() override {
        LONG refs = InterlockedDecrement(&m_refs);
        if (refs == 0) delete this;
        return static_cast<ULONG>(refs);
    }

    HRESULT STDMETHODCALLTYPE Initialize(LPCWSTR pszFilePath,
                                         DWORD) override {
        if (!pszFilePath || !*pszFilePath) return E_INVALIDARG;
        m_path = pszFilePath;
        return S_OK;
    }

    HRESULT STDMETHODCALLTYPE Initialize(IStream *stream, DWORD) override {
        if (!stream) return E_INVALIDARG;
        if (m_stream) m_stream->Release();
        m_stream = stream;
        m_stream->AddRef();
        return S_OK;
    }

    HRESULT STDMETHODCALLTYPE Initialize(IShellItem *item, DWORD) override {
        if (!item) return E_INVALIDARG;
        PWSTR path = nullptr;
        HRESULT hr = item->GetDisplayName(SIGDN_FILESYSPATH, &path);
        if (FAILED(hr) || !path) return E_FAIL;
        m_path = path;
        CoTaskMemFree(path);
        return S_OK;
    }

    HRESULT STDMETHODCALLTYPE GetThumbnail(UINT cx, HBITMAP *phbmp,
                                           WTS_ALPHATYPE *pdwAlpha) override {
        if (!phbmp || !pdwAlpha) return E_POINTER;
        *phbmp = nullptr;
        *pdwAlpha = WTSAT_ARGB;

        std::vector<BYTE> png;
        std::vector<BYTE> prefix;
        if (!m_path.empty()) {
            if (ReadFileBytes(m_path.c_str(), 512 * 1024, prefix))
                ExtractEmbeddedThumbnail(prefix, png);
        } else if (m_stream) {
            if (ReadStreamPrefix(m_stream, 512 * 1024, prefix))
                ExtractEmbeddedThumbnail(prefix, png);
        }

        std::wstring tempSource;
        if (png.empty()) {
            std::wstring source = m_path;
            if (source.empty() && m_stream) {
                wchar_t tempDir[MAX_PATH + 1];
                DWORD dirLen = GetTempPathW(MAX_PATH, tempDir);
                if (dirLen == 0 || dirLen > MAX_PATH) return E_FAIL;
                wchar_t tempFile[MAX_PATH + 1];
                if (GetTempFileNameW(tempDir, L"sdr", 0, tempFile) == 0)
                    return E_FAIL;
                if (!CopyStreamToFile(m_stream, tempFile, 128 * 1024 * 1024)) {
                    DeleteFileW(tempFile);
                    return E_FAIL;
                }
                tempSource = tempFile;
                source = tempSource;
            }
            if (source.empty() || !RenderViaCli(source, png)) {
                if (!tempSource.empty()) DeleteFileW(tempSource.c_str());
                return E_FAIL;
            }
            if (!tempSource.empty()) DeleteFileW(tempSource.c_str());
        }

        if (!PngToHBitmap(png, cx, phbmp)) return E_FAIL;
        return S_OK;
    }

private:
    LONG m_refs;
    std::wstring m_path;
    IStream *m_stream;
};

class ThumbFactory : public IClassFactory {
public:
    ThumbFactory() : m_refs(1) {}
    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID riid,
                                             void **ppv) override {
        if (!ppv) return E_POINTER;
        *ppv = nullptr;
        if (IsEqualIID(riid, IID_IUnknown) || IsEqualIID(riid, IID_IClassFactory)) {
            *ppv = static_cast<IClassFactory *>(this);
            AddRef();
            return S_OK;
        }
        return E_NOINTERFACE;
    }
    ULONG STDMETHODCALLTYPE AddRef() override {
        return static_cast<ULONG>(InterlockedIncrement(&m_refs));
    }
    ULONG STDMETHODCALLTYPE Release() override {
        LONG refs = InterlockedDecrement(&m_refs);
        if (refs == 0) delete this;
        return static_cast<ULONG>(refs);
    }
    HRESULT STDMETHODCALLTYPE CreateInstance(IUnknown *outer, REFIID riid,
                                             void **ppv) override {
        if (outer) return CLASS_E_NOAGGREGATION;
        if (!ppv) return E_POINTER;
        *ppv = nullptr;
        ThumbProvider *provider = new (std::nothrow) ThumbProvider();
        if (!provider) return E_OUTOFMEMORY;
        HRESULT hr = provider->QueryInterface(riid, ppv);
        provider->Release();
        return hr;
    }
    HRESULT STDMETHODCALLTYPE LockServer(BOOL lock) override {
        if (lock)
            InterlockedIncrement(&g_serverLocks);
        else
            InterlockedDecrement(&g_serverLocks);
        return S_OK;
    }

private:
    LONG m_refs;
};

extern "C" BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        g_module = instance;
        DisableThreadLibraryCalls(instance);
    }
    return TRUE;
}

extern "C" __declspec(dllexport) HRESULT STDAPICALLTYPE
DllGetClassObject(REFCLSID clsid, REFIID riid, void **ppv) {
    if (!ppv) return E_POINTER;
    *ppv = nullptr;
    CLSID target = {};
    if (FAILED(CLSIDFromString(kClsidStr, &target)) ||
        !IsEqualCLSID(clsid, target)) {
        return CLASS_E_CLASSNOTAVAILABLE;
    }
    ThumbFactory *factory = new (std::nothrow) ThumbFactory();
    if (!factory) return E_OUTOFMEMORY;
    HRESULT hr = factory->QueryInterface(riid, ppv);
    factory->Release();
    return hr;
}

extern "C" __declspec(dllexport) HRESULT STDAPICALLTYPE DllCanUnloadNow() {
    return (g_serverLocks == 0 && g_objectCount == 0) ? S_OK : S_FALSE;
}

extern "C" __declspec(dllexport) HRESULT STDAPICALLTYPE DllRegisterServer() {
    wchar_t modulePath[MAX_PATH * 4];
    DWORD len = GetModuleFileNameW(g_module, modulePath, MAX_PATH * 4);
    if (len == 0 || len >= MAX_PATH * 4) return E_FAIL;
    std::wstring clsidKey = std::wstring(L"CLSID\\") + kClsidStr;
    HKEY key = nullptr;
    if (RegCreateKeyExW(HKEY_CLASSES_ROOT, clsidKey.c_str(), 0, nullptr, 0,
                        KEY_WRITE, nullptr, &key, nullptr) != ERROR_SUCCESS)
        return E_FAIL;
    const wchar_t *name = L"SilkDraw Thumbnail Provider";
    RegSetValueExW(key, nullptr, 0, REG_SZ,
                   reinterpret_cast<const BYTE *>(name),
                   static_cast<DWORD>((wcslen(name) + 1) * sizeof(wchar_t)));
    RegCloseKey(key);
    std::wstring inproc = clsidKey + L"\\InprocServer32";
    if (RegCreateKeyExW(HKEY_CLASSES_ROOT, inproc.c_str(), 0, nullptr, 0,
                        KEY_WRITE, nullptr, &key, nullptr) != ERROR_SUCCESS)
        return E_FAIL;
    RegSetValueExW(key, nullptr, 0, REG_SZ,
                   reinterpret_cast<const BYTE *>(modulePath),
                   static_cast<DWORD>((wcslen(modulePath) + 1) * sizeof(wchar_t)));
    const wchar_t *model = L"Apartment";
    RegSetValueExW(key, L"ThreadingModel", 0, REG_SZ,
                   reinterpret_cast<const BYTE *>(model),
                   static_cast<DWORD>((wcslen(model) + 1) * sizeof(wchar_t)));
    RegCloseKey(key);
    return S_OK;
}

extern "C" __declspec(dllexport) HRESULT STDAPICALLTYPE DllUnregisterServer() {
    std::wstring clsidKey = std::wstring(L"CLSID\\") + kClsidStr;
    RegDeleteTreeW(HKEY_CLASSES_ROOT, clsidKey.c_str());
    return S_OK;
}
