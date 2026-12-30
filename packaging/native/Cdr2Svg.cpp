// Conversor nativo CorelDRAW (.cdr/.cmx) -> SVG usando libcdr + librevenge.
// Uso: cdr2svg <entrada.cdr> <saida.svg>
// Se o arquivo tiver varias paginas, grava <saida.svg>.0.svg, .1.svg, ...
//
// As imagens embutidas nao sao mais despejadas em base64 dentro do SVG
// (um bitmap de 16556x9551 gerava um SVG de 843 MB e travava a abertura).
// O gerador grava cada imagem em um BMP separado ao lado do SVG, reduzindo
// bitmaps gigantes para no maximo 4096 px no maior lado.
#include <librevenge-stream/librevenge-stream.h>
#include <librevenge-generators/librevenge-generators.h>
#include <librevenge/librevenge.h>
#include <libcdr/libcdr.h>
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iostream>
#include <string>
#include <vector>

namespace {

const int kMaxImageSide = 4096;

inline uint16_t readU16(const unsigned char *p) {
    return static_cast<uint16_t>(p[0] | (p[1] << 8));
}
inline uint32_t readU32(const unsigned char *p) {
    return static_cast<uint32_t>(p[0]) |
           (static_cast<uint32_t>(p[1]) << 8) |
           (static_cast<uint32_t>(p[2]) << 16) |
           (static_cast<uint32_t>(p[3]) << 24);
}
inline void writeU16(unsigned char *p, uint16_t v) {
    p[0] = static_cast<unsigned char>(v & 0xFF);
    p[1] = static_cast<unsigned char>((v >> 8) & 0xFF);
}
inline void writeU32(unsigned char *p, uint32_t v) {
    p[0] = static_cast<unsigned char>(v & 0xFF);
    p[1] = static_cast<unsigned char>((v >> 8) & 0xFF);
    p[2] = static_cast<unsigned char>((v >> 16) & 0xFF);
    p[3] = static_cast<unsigned char>((v >> 24) & 0xFF);
}

std::string baseName(const std::string &path) {
    size_t pos = path.find_last_of("/\\");
    return pos == std::string::npos ? path : path.substr(pos + 1);
}

bool writeFile(const std::string &path, const unsigned char *data, size_t size) {
    std::ofstream out(path, std::ios::binary);
    if (!out) return false;
    out.write(reinterpret_cast<const char *>(data),
              static_cast<std::streamsize>(size));
    return out.good();
}

// Grava um BMP de 32 bits; se for grande demais, reduz com interpolacao
// bilinear preservando a orientacao original (top-down ou bottom-up).
bool writeBmpImage(const unsigned char *data, size_t size,
                   const std::string &path) {
    if (!data || size < 54 || data[0] != 'B' || data[1] != 'M')
        return writeFile(path, data, size);
    const uint32_t offset = readU32(data + 10);
    const int32_t width = static_cast<int32_t>(readU32(data + 18));
    const int32_t heightRaw = static_cast<int32_t>(readU32(data + 22));
    const uint16_t bpp = readU16(data + 28);
    const uint32_t compression = readU32(data + 30);
    const int32_t height = heightRaw < 0 ? -heightRaw : heightRaw;
    const bool topDown = heightRaw < 0;
    if (bpp != 32 || (compression != 0 && compression != 3) ||
        width <= 0 || height <= 0) {
        return writeFile(path, data, size);
    }
    const uint64_t srcStride = static_cast<uint64_t>(width) * 4u;
    const uint64_t srcBytes = srcStride * static_cast<uint64_t>(height);
    if (static_cast<uint64_t>(offset) + srcBytes > size)
        return writeFile(path, data, size);

    const int maxSide = std::max(width, height);
    if (maxSide <= kMaxImageSide)
        return writeFile(path, data, size);

    const double scale = static_cast<double>(kMaxImageSide) /
                         static_cast<double>(maxSide);
    const int newW = std::max(1, static_cast<int>(std::lround(width * scale)));
    const int newH = std::max(1, static_cast<int>(std::lround(height * scale)));
    const size_t dstStride = static_cast<size_t>(newW) * 4u;
    const size_t pixelOffset = 54;
    const size_t total = pixelOffset + dstStride * static_cast<size_t>(newH);
    std::vector<unsigned char> out(total, 0);

    out[0] = 'B'; out[1] = 'M';
    writeU32(out.data() + 2, static_cast<uint32_t>(total));
    writeU32(out.data() + 10, static_cast<uint32_t>(pixelOffset));
    writeU32(out.data() + 14, 40);
    writeU32(out.data() + 18, static_cast<uint32_t>(newW));
    writeU32(out.data() + 22,
             static_cast<uint32_t>(topDown ? -newH : newH));
    writeU16(out.data() + 26, 1);
    writeU16(out.data() + 28, 32);
    writeU32(out.data() + 30, 0);
    writeU32(out.data() + 34,
             static_cast<uint32_t>(dstStride * static_cast<size_t>(newH)));

    const double sx = static_cast<double>(width) / newW;
    const double sy = static_cast<double>(height) / newH;
    for (int y = 0; y < newH; ++y) {
        double fy = (y + 0.5) * sy - 0.5;
        if (fy < 0.0) fy = 0.0;
        if (fy > height - 1) fy = height - 1;
        int y0 = static_cast<int>(fy);
        int y1 = std::min(height - 1, y0 + 1);
        double wy = fy - y0;
        const unsigned char *srcRow0 = data + offset +
            static_cast<size_t>(y0) * srcStride;
        const unsigned char *srcRow1 = data + offset +
            static_cast<size_t>(y1) * srcStride;
        if (!topDown) {
            srcRow0 = data + offset +
                static_cast<size_t>(height - 1 - y0) * srcStride;
            srcRow1 = data + offset +
                static_cast<size_t>(height - 1 - y1) * srcStride;
        }
        unsigned char *dstRow = out.data() + pixelOffset +
            static_cast<size_t>(y) * dstStride;
        for (int x = 0; x < newW; ++x) {
            double fx = (x + 0.5) * sx - 0.5;
            if (fx < 0.0) fx = 0.0;
            if (fx > width - 1) fx = width - 1;
            int x0 = static_cast<int>(fx);
            int x1 = std::min(width - 1, x0 + 1);
            double wx = fx - x0;
            const unsigned char *p00 = srcRow0 + x0 * 4;
            const unsigned char *p10 = srcRow0 + x1 * 4;
            const unsigned char *p01 = srcRow1 + x0 * 4;
            const unsigned char *p11 = srcRow1 + x1 * 4;
            for (int c = 0; c < 4; ++c) {
                double top = p00[c] * (1.0 - wx) + p10[c] * wx;
                double bottom = p01[c] * (1.0 - wx) + p11[c] * wx;
                double value = top * (1.0 - wy) + bottom * wy;
                dstRow[x * 4 + c] =
                    static_cast<unsigned char>(std::lround(
                        std::max(0.0, std::min(255.0, value))));
            }
        }
    }
    return writeFile(path, out.data(), out.size());
}

const std::vector<unsigned char> &placeholderBmp() {
    static std::vector<unsigned char> bytes;
    if (bytes.empty()) {
        bytes.assign(58, 0);
        bytes[0] = 'B';
        bytes[1] = 'M';
        writeU32(bytes.data() + 2, 58);
        writeU32(bytes.data() + 10, 54);
        writeU32(bytes.data() + 14, 40);
        writeU32(bytes.data() + 18, 1);
        writeU32(bytes.data() + 22, 1);
        writeU16(bytes.data() + 26, 1);
        writeU16(bytes.data() + 28, 32);
        writeU32(bytes.data() + 34, 4);
    }
    return bytes;
}

class SilkDrawSvgGenerator : public librevenge::RVNGSVGDrawingGenerator {
public:
    SilkDrawSvgGenerator(librevenge::RVNGStringVector &pages,
                         const librevenge::RVNGString &ns,
                         const std::string &prefix)
        : RVNGSVGDrawingGenerator(pages, ns),
          prefix_(prefix),
          currentPage_(-1),
          imagesPerPage_(),
          imageNames_() {}

    void startPage(const librevenge::RVNGPropertyList &propList) override {
        ++currentPage_;
        if (static_cast<int>(imagesPerPage_.size()) <= currentPage_) {
            imagesPerPage_.resize(static_cast<size_t>(currentPage_ + 1), 0);
            imageNames_.resize(static_cast<size_t>(currentPage_ + 1));
        }
        RVNGSVGDrawingGenerator::startPage(propList);
    }

    void drawGraphicObject(const librevenge::RVNGPropertyList &propList) override {
        const librevenge::RVNGProperty *bin = propList["office:binary-data"];
        if (!bin) {
            RVNGSVGDrawingGenerator::drawGraphicObject(propList);
            return;
        }
        if (currentPage_ < 0) startPage(librevenge::RVNGPropertyList());
        librevenge::RVNGString encoded = bin->getStr();
        librevenge::RVNGBinaryData data(encoded);
        encoded.clear();
        const int index = imagesPerPage_[static_cast<size_t>(currentPage_)]++;
        const std::string filePath = prefix_ + ".img" +
            std::to_string(currentPage_) + "_" + std::to_string(index) + ".bmp";
        writeBmpImage(data.getDataBuffer(), static_cast<size_t>(data.size()),
                      filePath);
        imageNames_[static_cast<size_t>(currentPage_)].push_back(
            baseName(filePath));

        librevenge::RVNGPropertyList parts(propList);
        const std::vector<unsigned char> &placeholder = placeholderBmp();
        parts.insert("office:binary-data", placeholder.data(),
                     static_cast<unsigned long>(placeholder.size()));
        RVNGSVGDrawingGenerator::drawGraphicObject(parts);
    }

    std::string compactPage(unsigned int page, const std::string &source) const {
        const std::vector<unsigned char> &placeholderBytes = placeholderBmp();
        const std::string placeholder = static_cast<std::string>(
            librevenge::RVNGBinaryData(
                placeholderBytes.data(),
                static_cast<unsigned long>(placeholderBytes.size())
            ).getBase64Data().cstr());
        std::string text = source;
        const std::vector<std::string> empty;
        const std::vector<std::string> &names =
            page < imageNames_.size() ? imageNames_[page] : empty;
        size_t searchFrom = 0;
        for (const std::string &name : names) {
            size_t at = text.find(placeholder, searchFrom);
            if (at == std::string::npos) break;
            // Descobre o inicio do URI "data:image/...;base64," que
            // precede o base64 do marcador.
            size_t dataStart = text.rfind("data:", at);
            if (dataStart == std::string::npos || at - dataStart > 128)
                dataStart = at;
            text.replace(dataStart, at + placeholder.size() - dataStart,
                         name);
            searchFrom = dataStart + name.size();
        }
        return text;
    }

private:
    std::string prefix_;
    int currentPage_;
    std::vector<int> imagesPerPage_;
    std::vector<std::vector<std::string>> imageNames_;
};

} // namespace

int main(int argc, char **argv) {
    if (argc < 3) {
        std::cerr << "usage: cdr2svg input.cdr output.svg\n";
        return 2;
    }
    librevenge::RVNGFileStream input(argv[1]);
    librevenge::RVNGStringVector pages;
    librevenge::RVNGString ns("");
    SilkDrawSvgGenerator generator(pages, ns, argv[2]);
    bool parsed = false;
    bool isCdr = false;
    if (libcdr::CDRDocument::isSupported(&input)) {
        isCdr = true;
        parsed = libcdr::CDRDocument::parse(&input, &generator);
    } else {
        librevenge::RVNGFileStream cmxInput(argv[1]);
        if (libcdr::CMXDocument::isSupported(&cmxInput)) {
            parsed = libcdr::CMXDocument::parse(&cmxInput, &generator);
        }
    }
    if (!parsed) {
        std::cerr << "parse failed or unsupported file\n";
        return 4;
    }
    if (pages.empty()) {
        std::cerr << "no pages\n";
        return 5;
    }
    if (pages.size() == 1) {
        const std::string text = generator.compactPage(0, pages[0].cstr());
        std::ofstream out(argv[2], std::ios::binary);
        if (!out) return 6;
        out.write(text.data(), static_cast<std::streamsize>(text.size()));
        return out.good() ? 0 : 6;
    }
    for (unsigned int i = 0; i < pages.size(); ++i) {
        const std::string path =
            std::string(argv[2]) + "." + std::to_string(i) + ".svg";
        const std::string text = generator.compactPage(i, pages[i].cstr());
        std::ofstream out(path, std::ios::binary);
        if (!out) return 6;
        out.write(text.data(), static_cast<std::streamsize>(text.size()));
        if (!out.good()) return 6;
    }
    (void)isCdr;
    return 0;
}
