// Nucleo nativo e rapido do rastreamento de imagens (PowerTRACE) do SilkDraw.
// Recebe a imagem ja redimensionada (ARGB32/RGB32) e devolve, em um buffer
// binario, a paleta e os contornos simplificados por cor. O Python continua
// responsavel por gerar as curvas Bezier e os objetos editaveis.

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <unordered_map>
#include <utility>
#include <vector>

struct Entry {
    uint32_t count;
    int r, g, b;
};

struct Pt {
    int x, y;
};

struct PtF {
    double x, y;
};

typedef int (*TraceCancelFn)(void *);

static bool trace_cancelled(TraceCancelFn fn, void *user) {
    return fn && fn(user) != 0;
}

// Distancia perceptual simplificada (luma + croma): evita que cinzas de
// antialiasing (ex.: borda de texto preto no branco) sejam mapeados para
// uma cor saturada distante (ex.: azul) so por proximidade em RGB.
static int color_dist_sq(int r1, int g1, int b1, int r2, int g2, int b2) {
    const int y1 = (r1 * 77 + g1 * 150 + b1 * 29) >> 8;
    const int y2 = (r2 * 77 + g2 * 150 + b2 * 29) >> 8;
    const int cb1 = b1 - y1, cr1 = r1 - y1;
    const int cb2 = b2 - y2, cr2 = r2 - y2;
    const int dy = y1 - y2;
    const int dcb = cb1 - cb2;
    const int dcr = cr1 - cr2;
    return dy * dy + 4 * (dcb * dcb + dcr * dcr);
}

static void append_bytes(std::vector<uint8_t> &out, const void *data, size_t size) {
    const uint8_t *p = static_cast<const uint8_t *>(data);
    out.insert(out.end(), p, p + size);
}

static void append_i32(std::vector<uint8_t> &out, int32_t value) {
    append_bytes(out, &value, sizeof(value));
}

static void append_f64(std::vector<uint8_t> &out, double value) {
    append_bytes(out, &value, sizeof(value));
}

static std::vector<Pt> remove_collinear(const std::vector<Pt> &points) {
    const int count = static_cast<int>(points.size());
    if (count <= 4) return points;
    std::vector<Pt> cleaned;
    cleaned.reserve(points.size());
    for (int i = 0; i < count; ++i) {
        const Pt &prev = points[(i - 1 + count) % count];
        const Pt &cur = points[i];
        const Pt &nxt = points[(i + 1) % count];
        if ((prev.x == cur.x && cur.x == nxt.x) ||
            (prev.y == cur.y && cur.y == nxt.y))
            continue;
        cleaned.push_back(cur);
    }
    if (static_cast<int>(cleaned.size()) >= 3) return cleaned;
    return points;
}

static std::vector<Pt> rdp_open(const std::vector<Pt> &points, double tolerance) {
    const int count = static_cast<int>(points.size());
    if (count <= 2) return points;
    std::vector<char> keep(count, 0);
    keep[0] = 1;
    keep[count - 1] = 1;
    const double tol_sq = tolerance * tolerance;
    std::vector<std::pair<int, int>> stack;
    stack.push_back({0, count - 1});
    while (!stack.empty()) {
        auto range = stack.back();
        stack.pop_back();
        const int start = range.first;
        const int end = range.second;
        if (end <= start + 1) continue;
        const double sx = points[start].x;
        const double sy = points[start].y;
        const double dx = points[end].x - sx;
        const double dy = points[end].y - sy;
        const double denom = dx * dx + dy * dy;
        const double inv = denom > 1e-12 ? 1.0 / denom : 0.0;
        double max_dist_sq = -1.0;
        int max_index = -1;
        for (int i = start + 1; i < end; ++i) {
            const double px = points[i].x - sx;
            const double py = points[i].y - sy;
            double qx = px;
            double qy = py;
            if (inv != 0.0) {
                double t = (px * dx + py * dy) * inv;
                if (t < 0.0) t = 0.0;
                else if (t > 1.0) t = 1.0;
                qx = px - t * dx;
                qy = py - t * dy;
            }
            const double dist_sq = qx * qx + qy * qy;
            if (dist_sq > max_dist_sq) {
                max_dist_sq = dist_sq;
                max_index = i;
            }
        }
        if (max_dist_sq > tol_sq && max_index >= 0) {
            keep[max_index] = 1;
            stack.push_back({start, max_index});
            stack.push_back({max_index, end});
        }
    }
    std::vector<Pt> result;
    result.reserve(count);
    for (int i = 0; i < count; ++i) {
        if (keep[i]) result.push_back(points[i]);
    }
    return result;
}

static std::vector<PtF> rdp_open_f(const std::vector<PtF> &points,
                                   double tolerance) {
    const int count = static_cast<int>(points.size());
    if (count <= 2) return points;
    std::vector<char> keep(count, 0);
    keep[0] = 1;
    keep[count - 1] = 1;
    const double tol_sq = tolerance * tolerance;
    std::vector<std::pair<int, int>> stack;
    stack.push_back({0, count - 1});
    while (!stack.empty()) {
        auto range = stack.back();
        stack.pop_back();
        const int start = range.first;
        const int end = range.second;
        if (end <= start + 1) continue;
        const double sx = points[start].x;
        const double sy = points[start].y;
        const double dx = points[end].x - sx;
        const double dy = points[end].y - sy;
        const double denom = dx * dx + dy * dy;
        const double inv = denom > 1e-12 ? 1.0 / denom : 0.0;
        double max_dist_sq = -1.0;
        int max_index = -1;
        for (int i = start + 1; i < end; ++i) {
            const double px = points[i].x - sx;
            const double py = points[i].y - sy;
            double qx = px;
            double qy = py;
            if (inv != 0.0) {
                double t = (px * dx + py * dy) * inv;
                if (t < 0.0) t = 0.0;
                else if (t > 1.0) t = 1.0;
                qx = px - t * dx;
                qy = py - t * dy;
            }
            const double dist_sq = qx * qx + qy * qy;
            if (dist_sq > max_dist_sq) {
                max_dist_sq = dist_sq;
                max_index = i;
            }
        }
        if (max_dist_sq > tol_sq && max_index >= 0) {
            keep[max_index] = 1;
            stack.push_back({start, max_index});
            stack.push_back({max_index, end});
        }
    }
    std::vector<PtF> result;
    result.reserve(count);
    for (int i = 0; i < count; ++i) {
        if (keep[i]) result.push_back(points[i]);
    }
    return result;
}

static std::vector<PtF> simplify_closed_smooth(
    const std::vector<Pt> &raw, double tolerance) {
    // Suaviza o contorno em escada (media movel circular) antes do RDP,
    // como no fallback Python. Isso elimina o serrilhado de pixels e
    // permite que o ajuste de curvas Bezier (Python) gere curvas limpas.
    const int count = static_cast<int>(raw.size());
    if (count < 3) return {};
    std::vector<PtF> points;
    points.reserve(count);
    for (const Pt &pt : raw) {
        points.push_back({static_cast<double>(pt.x), static_cast<double>(pt.y)});
    }
    if (count >= 8) {
        const double weight = 0.28;
        for (int iter = 0; iter < 2; ++iter) {
            std::vector<PtF> nxt;
            nxt.reserve(count);
            for (int i = 0; i < count; ++i) {
                const PtF &prev = points[(i - 1 + count) % count];
                const PtF &cur = points[i];
                const PtF &next = points[(i + 1) % count];
                nxt.push_back({
                    cur.x * (1.0 - 2.0 * weight) + (prev.x + next.x) * weight,
                    cur.y * (1.0 - 2.0 * weight) + (prev.y + next.y) * weight,
                });
            }
            points.swap(nxt);
        }
    }
    if (count <= 3 || tolerance <= 0.0) return points;
    const PtF first = points[0];
    int far_index = 1;
    double far_dist = -1.0;
    for (int i = 1; i < count; ++i) {
        const double dx = points[i].x - first.x;
        const double dy = points[i].y - first.y;
        const double dist = dx * dx + dy * dy;
        if (dist > far_dist) {
            far_dist = dist;
            far_index = i;
        }
    }
    std::vector<PtF> first_half(points.begin(), points.begin() + far_index + 1);
    std::vector<PtF> second_input(points.begin() + far_index, points.end());
    second_input.push_back(points[0]);
    std::vector<PtF> h1 = rdp_open_f(first_half, tolerance);
    std::vector<PtF> h2 = rdp_open_f(second_input, tolerance);
    std::vector<PtF> merged;
    merged.reserve(h1.size() + h2.size());
    for (size_t i = 0; i + 1 < h1.size(); ++i) merged.push_back(h1[i]);
    for (size_t i = 0; i + 1 < h2.size(); ++i) merged.push_back(h2[i]);
    std::vector<PtF> cleaned;
    cleaned.reserve(merged.size());
    for (const PtF &pt : merged) {
        if (cleaned.empty() ||
            std::fabs(cleaned.back().x - pt.x) > 1e-9 ||
            std::fabs(cleaned.back().y - pt.y) > 1e-9)
            cleaned.push_back(pt);
    }
    if (cleaned.size() > 1 &&
        std::fabs(cleaned.front().x - cleaned.back().x) < 1e-9 &&
        std::fabs(cleaned.front().y - cleaned.back().y) < 1e-9)
        cleaned.pop_back();
    return cleaned;
}

static std::vector<Entry> entries_from_counts(
    const std::unordered_map<uint32_t, uint32_t> &counts) {
    std::vector<Entry> entries;
    entries.reserve(counts.size());
    for (const auto &item : counts) {
        const uint32_t rgb = item.first;
        Entry e;
        e.count = item.second;
        e.r = static_cast<int>((rgb >> 16) & 255);
        e.g = static_cast<int>((rgb >> 8) & 255);
        e.b = static_cast<int>(rgb & 255);
        entries.push_back(e);
    }
    std::sort(entries.begin(), entries.end(), [](const Entry &a, const Entry &b) {
        if (a.count != b.count) return a.count > b.count;
        if (a.r != b.r) return a.r < b.r;
        if (a.g != b.g) return a.g < b.g;
        return a.b < b.b;
    });
    return entries;
}

static std::vector<Entry> median_cut(std::vector<Entry> entries, int max_colors);

static bool near_seed(const std::vector<Entry> &seeds, int r, int g, int b) {
    for (const Entry &s : seeds) {
        const int dr = s.r - r;
        const int dg = s.g - g;
        const int db = s.b - b;
        if (dr * dr + dg * dg + db * db <= 24 * 24) return true;
    }
    return false;
}

static std::vector<Entry> pick_color_seeds(
    const std::vector<Entry> &entries, uint64_t total, int max_colors,
    double fraction) {
    const double threshold = std::max(1.0, static_cast<double>(total) * fraction);
    std::vector<Entry> seeds;
    for (const Entry &e : entries) {
        if (static_cast<double>(e.count) < threshold) break;
        if (near_seed(seeds, e.r, e.g, e.b)) continue;
        if (static_cast<int>(seeds.size()) >= max_colors) break;
        Entry s = e;
        s.count = 0;
        seeds.push_back(s);
    }
    return seeds;
}

static std::vector<Entry> predominant_flat_palette(
    const std::vector<Entry> &entries, uint64_t total, int max_colors) {
    if (entries.empty() || max_colors <= 0 || total == 0) return {};
    std::vector<Entry> seeds = pick_color_seeds(entries, total, max_colors, 0.002);
    uint64_t uncovered = 0;
    for (const Entry &e : entries) {
        if (!near_seed(seeds, e.r, e.g, e.b)) uncovered += e.count;
    }
    if (!seeds.empty() &&
        static_cast<double>(uncovered) / static_cast<double>(total) <= 0.15) {
        return seeds;
    }
    const int remaining = max_colors - static_cast<int>(seeds.size());
    if (remaining <= 0) return seeds;
    // Parte restante (fotos, gradientes ou cores nao chapadas): quantiza
    // adaptativamente apenas os tons que nao pertencem as cores chapadas.
    std::vector<uint64_t> bin_counts(1 << 15, 0);
    for (const Entry &e : entries) {
        if (near_seed(seeds, e.r, e.g, e.b)) continue;
        const int key = ((e.r >> 3) << 10) | ((e.g >> 3) << 5) | (e.b >> 3);
        bin_counts[key] += e.count;
    }
    std::vector<Entry> bins;
    for (int key = 0; key < (1 << 15); ++key) {
        if (!bin_counts[key]) continue;
        const int r = (((key >> 10) & 31) * 255) / 31;
        const int g = (((key >> 5) & 31) * 255) / 31;
        const int b = ((key & 31) * 255) / 31;
        bins.push_back({static_cast<uint32_t>(bin_counts[key]), r, g, b});
    }
    std::vector<Entry> extra = median_cut(bins, remaining);
    std::vector<Entry> result = seeds;
    for (const Entry &p : extra) {
        bool dup = false;
        for (const Entry &q : result) {
            if (q.r == p.r && q.g == p.g && q.b == p.b) { dup = true; break; }
        }
        if (!dup) result.push_back(p);
    }
    return result;
}

static std::vector<Entry> median_cut(std::vector<Entry> entries, int max_colors) {
    std::vector<Entry> result;
    if (entries.empty()) return result;
    if (static_cast<int>(entries.size()) <= max_colors) {
        for (const Entry &e : entries) {
            Entry p = e;
            p.count = 0;
            result.push_back(p);
        }
        return result;
    }
    std::vector<std::vector<Entry>> boxes;
    boxes.push_back(std::move(entries));
    while (static_cast<int>(boxes.size()) < max_colors) {
        int best_index = -1;
        double best_score = -1.0;
        int best_axis = 0;
        for (size_t index = 0; index < boxes.size(); ++index) {
            const auto &box = boxes[index];
            if (box.size() <= 1) continue;
            uint64_t total = 0;
            int mins[3] = {255, 255, 255};
            int maxs[3] = {0, 0, 0};
            for (const Entry &e : box) {
                total += e.count;
                int vals[3] = {e.r, e.g, e.b};
                for (int c = 0; c < 3; ++c) {
                    if (vals[c] < mins[c]) mins[c] = vals[c];
                    if (vals[c] > maxs[c]) maxs[c] = vals[c];
                }
            }
            int ranges[3] = {maxs[0] - mins[0], maxs[1] - mins[1],
                             maxs[2] - mins[2]};
            int span = std::max(ranges[0], std::max(ranges[1], ranges[2]));
            if (span <= 0) continue;
            int axis = 0;
            if (ranges[1] > ranges[axis]) axis = 1;
            if (ranges[2] > ranges[axis]) axis = 2;
            const double score = static_cast<double>(span) * std::sqrt(static_cast<double>(total));
            if (score > best_score) {
                best_score = score;
                best_index = static_cast<int>(index);
                best_axis = axis;
            }
        }
        if (best_index < 0) break;
        auto &box = boxes[best_index];
        const int axis = best_axis;
        std::sort(box.begin(), box.end(), [axis](const Entry &a, const Entry &b) {
            if (axis == 0) return a.r < b.r;
            if (axis == 1) return a.g < b.g;
            return a.b < b.b;
        });
        uint64_t total = 0;
        for (const Entry &e : box) total += e.count;
        if (total == 0) break;
        const double target = static_cast<double>(total) / 2.0;
        uint64_t accumulated = 0;
        int split = 1;
        for (size_t pos = 0; pos < box.size(); ++pos) {
            accumulated += box[pos].count;
            if (static_cast<double>(accumulated) >= target) {
                split = static_cast<int>(pos) + 1;
                break;
            }
        }
        split = std::max(1, std::min(static_cast<int>(box.size()) - 1, split));
        std::vector<Entry> left(box.begin(), box.begin() + split);
        std::vector<Entry> right(box.begin() + split, box.end());
        if (left.empty() || right.empty()) break;
        boxes[best_index] = std::move(left);
        boxes.push_back(std::move(right));
    }
    std::vector<Entry> palette;
    for (const auto &box : boxes) {
        uint64_t total = 0;
        uint64_t sr = 0, sg = 0, sb = 0;
        for (const Entry &e : box) {
            total += e.count;
            sr += static_cast<uint64_t>(e.count) * e.r;
            sg += static_cast<uint64_t>(e.count) * e.g;
            sb += static_cast<uint64_t>(e.count) * e.b;
        }
        if (!total) continue;
        Entry p;
        p.count = 0;
        p.r = std::max(0, std::min(255, static_cast<int>(std::lround(static_cast<double>(sr) / total))));
        p.g = std::max(0, std::min(255, static_cast<int>(std::lround(static_cast<double>(sg) / total))));
        p.b = std::max(0, std::min(255, static_cast<int>(std::lround(static_cast<double>(sb) / total))));
        palette.push_back(p);
    }
    // Remove duplicadas mantendo a ordem.
    std::vector<Entry> unique;
    for (const Entry &p : palette) {
        bool dup = false;
        for (const Entry &q : unique) {
            if (q.r == p.r && q.g == p.g && q.b == p.b) {
                dup = true;
                break;
            }
        }
        if (!dup) unique.push_back(p);
    }
    return unique;
}

static std::vector<Entry> refine_palette(
    const std::vector<Entry> &entries, const std::vector<Entry> &palette,
    int iterations = 3) {
    if (entries.empty() || palette.empty()) return palette;
    std::vector<Entry> centers = palette;
    for (int iter = 0; iter < iterations; ++iter) {
        const size_t n = centers.size();
        std::vector<uint64_t> total(n, 0);
        std::vector<uint64_t> sr(n, 0), sg(n, 0), sb(n, 0);
        for (const Entry &e : entries) {
            if (e.count == 0) continue;
            int best = 0;
            int best_dist = 1 << 30;
            for (size_t idx = 0; idx < n; ++idx) {
                const Entry &p = centers[idx];
                const int dist = color_dist_sq(p.r, p.g, p.b, e.r, e.g, e.b);
                if (dist < best_dist) {
                    best_dist = dist;
                    best = static_cast<int>(idx);
                    if (dist == 0) break;
                }
            }
            total[best] += e.count;
            sr[best] += static_cast<uint64_t>(e.count) * e.r;
            sg[best] += static_cast<uint64_t>(e.count) * e.g;
            sb[best] += static_cast<uint64_t>(e.count) * e.b;
        }
        bool changed = false;
        for (size_t idx = 0; idx < n; ++idx) {
            if (!total[idx]) continue;
            const double inv = 1.0 / static_cast<double>(total[idx]);
            Entry p;
            p.count = 0;
            p.r = std::max(0, std::min(255, static_cast<int>(
                static_cast<double>(sr[idx]) * inv + 0.5)));
            p.g = std::max(0, std::min(255, static_cast<int>(
                static_cast<double>(sg[idx]) * inv + 0.5)));
            p.b = std::max(0, std::min(255, static_cast<int>(
                static_cast<double>(sb[idx]) * inv + 0.5)));
            if (p.r != centers[idx].r || p.g != centers[idx].g ||
                p.b != centers[idx].b) {
                changed = true;
                centers[idx] = p;
            }
        }
        if (!changed) break;
    }
    std::vector<Entry> unique;
    for (const Entry &p : centers) {
        bool dup = false;
        for (const Entry &q : unique) {
            if (q.r == p.r && q.g == p.g && q.b == p.b) {
                dup = true;
                break;
            }
        }
        if (!dup) {
            Entry out = p;
            out.count = 0;
            unique.push_back(out);
        }
    }
    return unique;
}

static void despeckle_labels(std::vector<uint16_t> &labels, int width,
                             int height, int min_area,
                             TraceCancelFn cancel_fn = nullptr,
                             void *cancel_user = nullptr) {
    if (min_area <= 1 || width <= 0 || height <= 0) return;
    const size_t total = static_cast<size_t>(width) * height;
    std::vector<uint8_t> visited(total, 0);
    std::vector<std::pair<size_t, uint16_t>> changes;
    std::vector<size_t> stack;
    std::vector<size_t> component;
    stack.reserve(4096);
    component.reserve(4096);
    for (size_t start = 0; start < total; ++start) {
        if ((start & 4095) == 0 && trace_cancelled(cancel_fn, cancel_user)) return;
        if (visited[start]) continue;
        const uint16_t cid = labels[start];
        if (cid == 0xFFFF) {
            visited[start] = 1;
            continue;
        }
        visited[start] = 1;
        stack.clear();
        component.clear();
        stack.push_back(start);
        uint32_t flood_steps = 0;
        while (!stack.empty()) {
            if (((++flood_steps) & 16383) == 0 &&
                trace_cancelled(cancel_fn, cancel_user)) return;
            const size_t pos = stack.back();
            stack.pop_back();
            component.push_back(pos);
            const int y = static_cast<int>(pos / width);
            const int x = static_cast<int>(pos - static_cast<size_t>(y) * width);
            if (x > 0) {
                const size_t nb = pos - 1;
                if (!visited[nb] && labels[nb] == cid) {
                    visited[nb] = 1;
                    stack.push_back(nb);
                }
            }
            if (x < width - 1) {
                const size_t nb = pos + 1;
                if (!visited[nb] && labels[nb] == cid) {
                    visited[nb] = 1;
                    stack.push_back(nb);
                }
            }
            if (y > 0) {
                const size_t nb = pos - static_cast<size_t>(width);
                if (!visited[nb] && labels[nb] == cid) {
                    visited[nb] = 1;
                    stack.push_back(nb);
                }
            }
            if (y < height - 1) {
                const size_t nb = pos + static_cast<size_t>(width);
                if (!visited[nb] && labels[nb] == cid) {
                    visited[nb] = 1;
                    stack.push_back(nb);
                }
            }
        }
        if (static_cast<int>(component.size()) >= min_area) continue;
        std::vector<std::pair<uint16_t, int>> counts;
        auto add_neighbor = [&](size_t nb, uint16_t label) {
            if (label == cid || label == 0xFFFF) return;
            for (auto &entry : counts) {
                if (entry.first == label) {
                    ++entry.second;
                    return;
                }
            }
            counts.push_back({label, 1});
        };
        for (size_t pos : component) {
            const int y = static_cast<int>(pos / width);
            const int x = static_cast<int>(pos - static_cast<size_t>(y) * width);
            if (x > 0) add_neighbor(pos - 1, labels[pos - 1]);
            if (x < width - 1) add_neighbor(pos + 1, labels[pos + 1]);
            if (y > 0) add_neighbor(pos - static_cast<size_t>(width), labels[pos - static_cast<size_t>(width)]);
            if (y < height - 1) add_neighbor(pos + static_cast<size_t>(width), labels[pos + static_cast<size_t>(width)]);
        }
        if (counts.empty()) {
            // Respingo cercado apenas pelo fundo removido: descarta.
            for (size_t pos : component) changes.push_back({pos, 0xFFFF});
            continue;
        }
        uint16_t target = counts[0].first;
        int best = counts[0].second;
        for (const auto &entry : counts) {
            if (entry.second > best) {
                best = entry.second;
                target = entry.first;
            }
        }
        for (size_t pos : component) changes.push_back({pos, target});
    }
    for (const auto &change : changes) labels[change.first] = change.second;
}

struct OutSlots {
    int32_t v1 = -1;
    int32_t v2 = -1;
};

class Tracer {
public:
    Tracer(const uint8_t *pixels, int width, int height, int has_alpha,
           int mode, int max_colors, int detail, int remove_mode,
           int threshold, int flat_colors, int merge_adjacent, int remove_rgb,
           TraceCancelFn cancel_fn, void *cancel_user,
           std::vector<uint8_t> &out)
        : pixels_(pixels), width_(width), height_(height), has_alpha_(has_alpha),
          mode_(mode), max_colors_(max_colors), detail_(detail),
          remove_mode_(remove_mode), threshold_(threshold),
          flat_colors_(flat_colors), merge_adjacent_(merge_adjacent),
          remove_rgb_(remove_rgb), cancel_fn_(cancel_fn),
          cancel_user_(cancel_user), out_(out) {}

    bool cancelled() const {
        return trace_cancelled(cancel_fn_, cancel_user_);
    }

    int run() {
        const size_t total = static_cast<size_t>(width_) * height_;
        if (total == 0) return 1;
        std::unordered_map<uint32_t, uint32_t> exact_counts;
        exact_counts.reserve(std::min<size_t>(total, 262144));
        uint32_t gray_counts[256] = {};
        const uint32_t *px32 = reinterpret_cast<const uint32_t *>(pixels_);
        for (size_t i = 0; i < total; ++i) {
            if ((i & 262143) == 0 && cancelled()) return 2;
            const uint32_t px = px32[i];
            if (has_alpha_ && ((px >> 24) & 255) < 128) continue;
            const uint32_t rgb = px & 0xFFFFFFu;
            if (mode_ == 1) {
                const int r = (rgb >> 16) & 255;
                const int g = (rgb >> 8) & 255;
                const int b = rgb & 255;
                const int gray = (r * 77 + g * 150 + b * 29) >> 8;
                gray_counts[gray]++;
            } else {
                exact_counts[rgb]++;
            }
        }
        if (mode_ != 1 && exact_counts.empty()) return 1;
        if (mode_ == 1) {
            uint64_t sum = 0;
            for (uint32_t v : gray_counts) sum += v;
            if (!sum) return 1;
        }

        std::vector<Entry> palette;
        if (mode_ == 2) {
            Entry black{0, 0, 0, 0};
            Entry white{0, 255, 255, 255};
            palette = {black, white};
        } else if (mode_ == 1) {
            std::vector<Entry> entries;
            entries.reserve(256);
            uint64_t total_gray = 0;
            for (int g = 0; g < 256; ++g) {
                if (gray_counts[g]) {
                    entries.push_back({gray_counts[g], g, g, g});
                    total_gray += gray_counts[g];
                }
            }
            bool used_flat = false;
            if (flat_colors_) {
                std::vector<Entry> flat = flat_gray_palette(entries, total_gray, max_colors_);
                if (!flat.empty()) {
                    palette = flat;
                    used_flat = true;
                }
            }
            if (!used_flat) {
                if (static_cast<int>(entries.size()) <= max_colors_) {
                    std::sort(entries.begin(), entries.end(), [](const Entry &a, const Entry &b) {
                        return a.r < b.r;
                    });
                    for (const Entry &e : entries) palette.push_back({0, e.r, e.g, e.b});
                } else {
                    palette = refine_palette(entries, median_cut(entries, max_colors_));
                }
            }
        } else {
            std::vector<Entry> entries = entries_from_counts(exact_counts);
            uint64_t total_pixels = 0;
            for (const Entry &e : entries) total_pixels += e.count;
            bool used_flat = false;
            if (flat_colors_) {
                std::vector<Entry> flat = predominant_flat_palette(entries, total_pixels, max_colors_);
                if (!flat.empty()) {
                    palette = flat;
                    used_flat = true;
                }
            }
            if (!used_flat) {
                if (static_cast<int>(exact_counts.size()) <= max_colors_) {
                    for (const Entry &e : entries) palette.push_back({0, e.r, e.g, e.b});
                } else {
                    std::vector<uint64_t> bin_counts(1 << 15, 0);
                    for (const Entry &e : entries) {
                        const int key = ((e.r >> 3) << 10) | ((e.g >> 3) << 5) | (e.b >> 3);
                        bin_counts[key] += e.count;
                    }
                    std::vector<Entry> bins;
                    for (int key = 0; key < (1 << 15); ++key) {
                        if (!bin_counts[key]) continue;
                        const int r = (((key >> 10) & 31) * 255) / 31;
                        const int g = (((key >> 5) & 31) * 255) / 31;
                        const int b = ((key & 31) * 255) / 31;
                        bins.push_back({static_cast<uint32_t>(bin_counts[key]), r, g, b});
                    }
                    palette = refine_palette(bins, median_cut(bins, max_colors_));
                }
            }
        }
        if (cancelled()) return 2;
        if (palette.empty()) return 1;
        palette_ = palette;

        std::vector<uint16_t> labels(total, 0xFFFF);
        if (mode_ == 2) {
            for (size_t i = 0; i < total; ++i) {
                if ((i & 262143) == 0 && cancelled()) return 2;
                const uint32_t px = px32[i];
                if (has_alpha_ && ((px >> 24) & 255) < 128) continue;
                const uint32_t rgb = px & 0xFFFFFFu;
                const int r = (rgb >> 16) & 255;
                const int g = (rgb >> 8) & 255;
                const int b = rgb & 255;
                const int lum = (r * 77 + g * 150 + b * 29) >> 8;
                labels[i] = lum < threshold_ ? 0 : 1;
            }
        } else if (mode_ == 1) {
            std::vector<uint8_t> gray_lut(256, 0);
            for (int gray = 0; gray < 256; ++gray) {
                int best = 0;
                int best_dist = 1 << 30;
                for (size_t idx = 0; idx < palette_.size(); ++idx) {
                    const int dist = (palette_[idx].r - gray) * (palette_[idx].r - gray);
                    if (dist < best_dist) {
                        best_dist = dist;
                        best = static_cast<int>(idx);
                    }
                }
                gray_lut[gray] = static_cast<uint8_t>(best);
            }
            for (size_t i = 0; i < total; ++i) {
                if ((i & 262143) == 0 && cancelled()) return 2;
                const uint32_t px = px32[i];
                if (has_alpha_ && ((px >> 24) & 255) < 128) continue;
                const uint32_t rgb = px & 0xFFFFFFu;
                const int r = (rgb >> 16) & 255;
                const int g = (rgb >> 8) & 255;
                const int b = rgb & 255;
                const int gray = (r * 77 + g * 150 + b * 29) >> 8;
                labels[i] = gray_lut[gray];
            }
        } else {
            // Mapeia cada cor exata da imagem para a cor mais proxima da
            // paleta (sem quantizacao em cubos de 5 bits, que trocava
            // cores vizinhas e sujava bordas/detalhes).
            std::unordered_map<uint32_t, uint8_t> exact_labels;
            exact_labels.reserve(exact_counts.size() * 2 + 1);
            size_t color_counter = 0;
            for (const auto &item : exact_counts) {
                if ((++color_counter & 4095) == 0 && cancelled()) return 2;
                const uint32_t rgb = item.first;
                const int r = (rgb >> 16) & 255;
                const int g = (rgb >> 8) & 255;
                const int b = rgb & 255;
                int best = 0;
                int best_dist = 1 << 30;
                for (size_t idx = 0; idx < palette_.size(); ++idx) {
                    const Entry &p = palette_[idx];
                    const int dist = color_dist_sq(p.r, p.g, p.b, r, g, b);
                    if (dist < best_dist) {
                        best_dist = dist;
                        best = static_cast<int>(idx);
                        if (dist == 0) break;
                    }
                }
                exact_labels.emplace(rgb, static_cast<uint8_t>(best));
            }
            for (size_t i = 0; i < total; ++i) {
                if ((i & 262143) == 0 && cancelled()) return 2;
                const uint32_t px = px32[i];
                if (has_alpha_ && ((px >> 24) & 255) < 128) continue;
                const uint32_t rgb = px & 0xFFFFFFu;
                auto it = exact_labels.find(rgb);
                if (it != exact_labels.end()) labels[i] = it->second;
            }
        }

        const int detail = std::max(0, std::min(100, detail_));
        // Area minima por componente: sempre remove respingos de 1-2 px
        // (mesmo no modo fiel), que viravam milhares de micro-objetos.
        int min_area = flat_colors_
            ? static_cast<int>(std::lround(
                  ((100.0 - detail) * (100.0 - detail)) / 60.0))
            : static_cast<int>(std::lround(
                  ((100.0 - detail) * (100.0 - detail)) / 300.0));
        min_area = std::max(flat_colors_ ? 3 : 1, min_area);
        // Escala com a resolucao do rastreio: no tamanho final um respingo
        // de poucos pixels e invisivel, mas virava milhares de objetos.
        const long long total_px =
            static_cast<long long>(width_) * height_;
        min_area = std::max(
            min_area, static_cast<int>(std::lround(total_px / 250000.0)));
        min_area = std::min(min_area, 32);
        despeckle_labels(labels, width_, height_, min_area,
                         cancel_fn_, cancel_user_);
        if (cancelled()) return 2;

        int remove_id = -1;
        bool remove_global = false;
        if (remove_mode_ == 1) {
            std::vector<uint32_t> border_counts(palette_.size(), 0);
            const int step_x = std::max(1, width_ / 64);
            const int step_y = std::max(1, height_ / 64);
            std::vector<int> samples;
            for (int x = 0; x < width_; x += step_x) {
                samples.push_back(x);
                samples.push_back((height_ - 1) * width_ + x);
            }
            for (int y = 0; y < height_; y += step_y) {
                samples.push_back(y * width_);
                samples.push_back(y * width_ + width_ - 1);
            }
            for (int pos : samples) {
                const uint16_t cid = labels[pos];
                if (cid == 0xFFFF) continue;
                border_counts[cid]++;
            }
            uint32_t best_count = 0;
            for (size_t cid = 0; cid < border_counts.size(); ++cid) {
                if (border_counts[cid] > best_count) {
                    best_count = border_counts[cid];
                    remove_id = static_cast<int>(cid);
                }
            }
        } else if (remove_mode_ == 2 || remove_mode_ == 3) {
            const int tr = (remove_rgb_ >> 16) & 255;
            const int tg = (remove_rgb_ >> 8) & 255;
            const int tb = remove_rgb_ & 255;
            int best = 0;
            int best_dist = 1 << 30;
            for (size_t idx = 0; idx < palette_.size(); ++idx) {
                const Entry &pe = palette_[idx];
                const int dist = color_dist_sq(pe.r, pe.g, pe.b, tr, tg, tb);
                if (dist < best_dist) {
                    best_dist = dist;
                    best = static_cast<int>(idx);
                }
            }
            remove_id = best;
            remove_global = true;
        }

        const double min_loop_area = std::max(0.5, min_area * 0.5);
        const double tolerance = flat_colors_
            ? (0.30 + (100 - detail) * 0.004)
            : (0.04 + (100 - detail) / 100.0 * 1.20);
        const int stride = width_ + 1;
        const int total_vertices = stride * (height_ + 1);
        std::vector<uint8_t> visited(total, 0);
        std::vector<OutSlots> outs(total_vertices);
        std::vector<int> touched;
        std::vector<int> component;
        std::vector<int> stack;
        component.reserve(4096);
        stack.reserve(4096);
        touched.reserve(4096);
        const size_t palette_size = palette_.size();
        std::vector<std::vector<std::vector<PtF>>> color_polygons(palette_size);
        std::vector<double> color_areas(palette_size, 0.0);
        std::vector<std::vector<Pt>> loops_scratch;

        auto add_edge = [&](int u, int v) {
            if (outs[u].v1 == -1) {
                outs[u].v1 = v;
                touched.push_back(u);
            } else if (outs[u].v2 == -1) {
                outs[u].v2 = v;
            }
        };

        for (int start_index = 0; start_index < static_cast<int>(total); ++start_index) {
            if ((start_index & 4095) == 0 && cancelled()) return 2;
            if (visited[start_index]) continue;
            const uint16_t cid = labels[start_index];
            if (cid == 0xFFFF) {
                visited[start_index] = 1;
                continue;
            }
            visited[start_index] = 1;
            component.clear();
            stack.clear();
            stack.push_back(start_index);
            bool touches_border = false;
            uint32_t flood_steps = 0;
            while (!stack.empty()) {
                if (((++flood_steps) & 65535) == 0 && cancelled()) return 2;
                const int position = stack.back();
                stack.pop_back();
                component.push_back(position);
                const int y = position / width_;
                const int x = position - y * width_;
                if (x == 0 || y == 0 || x == width_ - 1 || y == height_ - 1)
                    touches_border = true;
                if (x > 0) {
                    const int nb = position - 1;
                    if (!visited[nb] && labels[nb] == cid) {
                        visited[nb] = 1;
                        stack.push_back(nb);
                    }
                }
                if (x < width_ - 1) {
                    const int nb = position + 1;
                    if (!visited[nb] && labels[nb] == cid) {
                        visited[nb] = 1;
                        stack.push_back(nb);
                    }
                }
                if (y > 0) {
                    const int nb = position - width_;
                    if (!visited[nb] && labels[nb] == cid) {
                        visited[nb] = 1;
                        stack.push_back(nb);
                    }
                }
                if (y < height_ - 1) {
                    const int nb = position + width_;
                    if (!visited[nb] && labels[nb] == cid) {
                        visited[nb] = 1;
                        stack.push_back(nb);
                    }
                }
                if (merge_adjacent_) {
                    if (x > 0 && y > 0) {
                        const int nb = position - width_ - 1;
                        if (!visited[nb] && labels[nb] == cid) {
                            visited[nb] = 1;
                            stack.push_back(nb);
                        }
                    }
                    if (x < width_ - 1 && y > 0) {
                        const int nb = position - width_ + 1;
                        if (!visited[nb] && labels[nb] == cid) {
                            visited[nb] = 1;
                            stack.push_back(nb);
                        }
                    }
                    if (x > 0 && y < height_ - 1) {
                        const int nb = position + width_ - 1;
                        if (!visited[nb] && labels[nb] == cid) {
                            visited[nb] = 1;
                            stack.push_back(nb);
                        }
                    }
                    if (x < width_ - 1 && y < height_ - 1) {
                        const int nb = position + width_ + 1;
                        if (!visited[nb] && labels[nb] == cid) {
                            visited[nb] = 1;
                            stack.push_back(nb);
                        }
                    }
                }
            }
            const int comp_size = static_cast<int>(component.size());
            if (!comp_size) continue;
            if (remove_id >= 0 && static_cast<int>(cid) == remove_id) {
                if (remove_global || touches_border) continue;
            }
            if (comp_size < min_area) continue;

            touched.clear();
            int edge_position_counter = 0;
            for (int position : component) {
                if ((++edge_position_counter & 65535) == 0 && cancelled())
                    return 2;
                const int y = position / width_;
                const int x = position - y * width_;
                if (y == 0 || labels[position - width_] != cid) {
                    const int u = y * stride + x;
                    add_edge(u, u + 1);
                }
                if (x == width_ - 1 || labels[position + 1] != cid) {
                    const int u = y * stride + x + 1;
                    add_edge(u, u + stride);
                }
                if (y == height_ - 1 || labels[position + width_] != cid) {
                    const int u = (y + 1) * stride + x + 1;
                    add_edge(u, u - 1);
                }
                if (x == 0 || labels[position - 1] != cid) {
                    const int u = (y + 1) * stride + x;
                    add_edge(u, u - stride);
                }
            }

            std::vector<Pt> loop_points;
            size_t touch_pos = 0;
            uint32_t loop_steps = 0;
            while (true) {
                if (((++loop_steps) & 4095) == 0 && cancelled()) return 2;
                int start_vertex = -1;
                while (touch_pos < touched.size()) {
                    const int v = touched[touch_pos];
                    if (outs[v].v1 != -1 || outs[v].v2 != -1) {
                        start_vertex = v;
                        break;
                    }
                    ++touch_pos;
                }
                if (start_vertex < 0) break;
                loop_points.clear();
                int current = start_vertex;
                int previous = -1;
                while (true) {
                    const int vy = current / stride;
                    const int vx = current - vy * stride;
                    loop_points.push_back({vx, vy});
                    int32_t a = outs[current].v1;
                    int32_t b = outs[current].v2;
                    if (a == -1 && b == -1) break;
                    int32_t next = -1;
                    if (a != -1 && b == -1) {
                        next = a;
                        outs[current].v1 = -1;
                    } else if (a == -1 && b != -1) {
                        next = b;
                        outs[current].v2 = -1;
                    } else {
                        int chosen = 1;
                        if (previous < 0) {
                            chosen = 1;
                        } else {
                            const int py = previous / stride;
                            const int px = previous - py * stride;
                            const int dxp = vx - px;
                            const int dyp = vy - py;
                            int in_dir;
                            if (dxp == 1) in_dir = 0;
                            else if (dyp == 1) in_dir = 1;
                            else if (dxp == -1) in_dir = 2;
                            else in_dir = 3;
                            const int ranks[4] = {1, 0, 3, 2};
                            auto out_dir_of = [&](int nv) {
                                const int ny = nv / stride;
                                const int nx = nv - ny * stride;
                                const int ddx = nx - vx;
                                const int ddy = ny - vy;
                                if (ddx == 1) return 0;
                                if (ddy == 1) return 1;
                                if (ddx == -1) return 2;
                                return 3;
                            };
                            const int ra = ranks[(out_dir_of(a) - in_dir + 4) & 3];
                            const int rb = ranks[(out_dir_of(b) - in_dir + 4) & 3];
                            chosen = (ra <= rb) ? 0 : 1;
                        }
                        if (chosen == 0) {
                            next = a;
                            outs[current].v1 = b;
                            outs[current].v2 = -1;
                        } else {
                            next = b;
                            outs[current].v2 = -1;
                        }
                    }
                    previous = current;
                    current = next;
                    if (current == start_vertex) break;
                }
                if (loop_points.size() < 3) continue;
                double area = 0.0;
                const size_t count_pts = loop_points.size();
                for (size_t i = 0; i < count_pts; ++i) {
                    const Pt &p1 = loop_points[i];
                    const Pt &p2 = loop_points[(i + 1) % count_pts];
                    area += static_cast<double>(p1.x) * p2.y - static_cast<double>(p2.x) * p1.y;
                }
                area = std::fabs(area) * 0.5;
                if (area < min_loop_area) continue;
                std::vector<PtF> simplified = simplify_closed_smooth(loop_points, tolerance);
                if (simplified.size() < 3) continue;
                color_polygons[cid].push_back(std::move(simplified));
                color_areas[cid] += area;
            }
            for (int v : touched) {
                outs[v].v1 = -1;
                outs[v].v2 = -1;
            }
        }

        // Serializa paleta + poligonos (formato SDT2 com coordenadas
        // fracionarias para contornos suaves em subpixel).
        append_i32(out_, 0x53445432);  // "SDT2"
        append_i32(out_, static_cast<int32_t>(palette_.size()));
        for (const Entry &p : palette_) {
            const uint8_t rgb[3] = {static_cast<uint8_t>(p.r), static_cast<uint8_t>(p.g),
                                    static_cast<uint8_t>(p.b)};
            append_bytes(out_, rgb, 3);
        }
        append_i32(out_, width_);
        append_i32(out_, height_);
        int group_count = 0;
        for (const auto &loops : color_polygons) {
            if (!loops.empty()) ++group_count;
        }
        append_i32(out_, group_count);
        for (size_t cid = 0; cid < color_polygons.size(); ++cid) {
            const auto &loops = color_polygons[cid];
            if (loops.empty()) continue;
            append_i32(out_, static_cast<int32_t>(cid));
            append_f64(out_, color_areas[cid]);
            append_i32(out_, static_cast<int32_t>(loops.size()));
            for (const auto &loop : loops) {
                append_i32(out_, static_cast<int32_t>(loop.size()));
                for (const PtF &pt : loop) {
                    append_f64(out_, pt.x);
                    append_f64(out_, pt.y);
                }
            }
        }
        return 0;
    }

private:
    static bool near_gray(const std::vector<Entry> &seeds, int gray) {
        for (const Entry &s : seeds) {
            if (std::abs(s.r - gray) <= 12) return true;
        }
        return false;
    }

    static std::vector<Entry> pick_gray_seeds(
        const std::vector<Entry> &entries, uint64_t total, int max_colors,
        double fraction) {
        const double threshold = std::max(1.0, static_cast<double>(total) * fraction);
        std::vector<Entry> seeds;
        for (const Entry &e : entries) {
            if (static_cast<double>(e.count) < threshold) break;
            if (near_gray(seeds, e.r)) continue;
            if (static_cast<int>(seeds.size()) >= max_colors) break;
            Entry s = e;
            s.count = 0;
            seeds.push_back(s);
        }
        return seeds;
    }

    static std::vector<Entry> flat_gray_palette(
        const std::vector<Entry> &entries, uint64_t total, int max_colors) {
        std::vector<Entry> sorted = entries;
        std::sort(sorted.begin(), sorted.end(), [](const Entry &a, const Entry &b) {
            if (a.count != b.count) return a.count > b.count;
            return a.r < b.r;
        });
        std::vector<Entry> seeds = pick_gray_seeds(sorted, total, max_colors, 0.002);
        uint64_t uncovered = 0;
        for (const Entry &e : sorted) {
            if (!near_gray(seeds, e.r)) uncovered += e.count;
        }
        if (!seeds.empty() &&
            static_cast<double>(uncovered) / static_cast<double>(total) <= 0.15) {
            return seeds;
        }
        const int remaining = max_colors - static_cast<int>(seeds.size());
        if (remaining <= 0) return seeds;
        std::vector<Entry> bins;
        for (const Entry &e : sorted) {
            if (near_gray(seeds, e.r)) continue;
            bins.push_back(e);
        }
        std::vector<Entry> extra = median_cut(bins, remaining);
        std::vector<Entry> result = seeds;
        for (const Entry &p : extra) {
            bool dup = false;
            for (const Entry &q : result) {
                if (q.r == p.r) { dup = true; break; }
            }
            if (!dup) result.push_back(p);
        }
        return result;
    }


    const uint8_t *pixels_;
    int width_, height_, has_alpha_, mode_, max_colors_, detail_;
    int remove_mode_, threshold_, flat_colors_, merge_adjacent_, remove_rgb_;
    TraceCancelFn cancel_fn_;
    void *cancel_user_;
    std::vector<uint8_t> &out_;
    std::vector<Entry> palette_;
};

static int run_trace_native(
    const unsigned char *pixels, int width, int height, int has_alpha,
    int mode, int max_colors, int detail, int remove_mode,
    int threshold, int flat_colors, int merge_adjacent, int remove_rgb,
    TraceCancelFn cancel_fn, void *cancel_user,
    unsigned char **out_data, int *out_size) {
    if (!out_data || !out_size) return -1;
    *out_data = nullptr;
    *out_size = 0;
    if (!pixels || width <= 0 || height <= 0) return 1;
    std::vector<uint8_t> out;
    out.reserve(4096);
    Tracer tracer(pixels, width, height, has_alpha, mode, max_colors, detail,
                  remove_mode, threshold, flat_colors, merge_adjacent,
                  remove_rgb, cancel_fn, cancel_user, out);
    const int status = tracer.run();
    if (status != 0) return status;
    const size_t size = out.size();
    unsigned char *buffer = static_cast<unsigned char *>(std::malloc(size));
    if (!buffer) return -1;
    std::memcpy(buffer, out.data(), size);
    *out_data = buffer;
    *out_size = static_cast<int>(size);
    return 0;
}

static int skeleton_dir_index(int dy, int dx) {
    static const int DY[8] = {-1, -1, -1, 0, 0, 1, 1, 1};
    static const int DX[8] = {-1, 0, 1, -1, 1, -1, 0, 1};
    for (int i = 0; i < 8; ++i) {
        if (DY[i] == dy && DX[i] == dx) return i;
    }
    return -1;
}

struct CenterPath {
    std::vector<Pt> points;
    double width;
    int closed;
    uint32_t color;
};

static int trace_centerline_mask(
    const std::vector<uint8_t> &mask, int width, int height, int detail,
    uint32_t color_rgb, TraceCancelFn cancel_fn, void *cancel_user,
    std::vector<CenterPath> &out_paths) {
    static const int DY[8] = {-1, -1, -1, 0, 0, 1, 1, 1};
    static const int DX[8] = {-1, 0, 1, -1, 1, -1, 0, 1};
    const int W = width + 2;
    const int H = height + 2;
    const size_t N = static_cast<size_t>(W) * H;
    std::vector<uint8_t> mask_pad(N, 0);
    bool any_foreground = false;
    for (int y = 0; y < height; ++y) {
        const size_t row = static_cast<size_t>(y) * width;
        const size_t prow = static_cast<size_t>(y + 1) * W + 1;
        for (int x = 0; x < width; ++x) {
            if (mask[row + x]) {
                mask_pad[prow + x] = 1;
                any_foreground = true;
            }
        }
    }
    if (!any_foreground) return 1;

    // Distancia aproximada ate o fundo (chamfer 3-4) para estimar a
    // espessura original dos tracos.
    const float INF = 1e6f;
    std::vector<float> dist(N, 0.0f);
    for (size_t i = 0; i < N; ++i) {
        if (mask_pad[i]) dist[i] = INF;
    }
    const float D1 = 1.0f;
    const float D2 = 1.41421356f;
    for (int y = 1; y < H - 1; ++y) {
        for (int x = 1; x < W - 1; ++x) {
            const size_t idx = static_cast<size_t>(y) * W + x;
            if (!mask_pad[idx]) continue;
            float d = dist[idx];
            d = std::min(d, dist[idx - W] + D1);
            d = std::min(d, dist[idx - 1] + D1);
            d = std::min(d, dist[idx - W - 1] + D2);
            d = std::min(d, dist[idx - W + 1] + D2);
            dist[idx] = d;
        }
    }
    for (int y = H - 2; y >= 1; --y) {
        for (int x = W - 2; x >= 1; --x) {
            const size_t idx = static_cast<size_t>(y) * W + x;
            if (!mask_pad[idx]) continue;
            float d = dist[idx];
            d = std::min(d, dist[idx + W] + D1);
            d = std::min(d, dist[idx + 1] + D1);
            d = std::min(d, dist[idx + W + 1] + D2);
            d = std::min(d, dist[idx + W - 1] + D2);
            dist[idx] = d;
        }
    }

    // Afinamento de Zhang-Suen: reduz os tracos a uma linha de 1 pixel
    // mantendo a topologia e os cruzamentos.
    std::vector<uint8_t> skel = mask_pad;
    std::vector<int> to_remove;
    bool changed = true;
    while (changed) {
        changed = false;
        if (trace_cancelled(cancel_fn, cancel_user)) return 2;
        for (int step = 0; step < 2; ++step) {
            to_remove.clear();
            for (int y = 1; y < H - 1; ++y) {
                const size_t row = static_cast<size_t>(y) * W;
                for (int x = 1; x < W - 1; ++x) {
                    const size_t idx = row + x;
                    if (!skel[idx]) continue;
                    const uint8_t p2 = skel[idx - W];
                    const uint8_t p3 = skel[idx - W + 1];
                    const uint8_t p4 = skel[idx + 1];
                    const uint8_t p5 = skel[idx + W + 1];
                    const uint8_t p6 = skel[idx + W];
                    const uint8_t p7 = skel[idx + W - 1];
                    const uint8_t p8 = skel[idx - 1];
                    const uint8_t p9 = skel[idx - W - 1];
                    const int B = p2 + p3 + p4 + p5 + p6 + p7 + p8 + p9;
                    if (B < 2 || B > 6) continue;
                    const int A = (p2 == 0 && p3 == 1) + (p3 == 0 && p4 == 1) +
                                  (p4 == 0 && p5 == 1) + (p5 == 0 && p6 == 1) +
                                  (p6 == 0 && p7 == 1) + (p7 == 0 && p8 == 1) +
                                  (p8 == 0 && p9 == 1) + (p9 == 0 && p2 == 1);
                    if (A != 1) continue;
                    if (step == 0) {
                        if ((p2 && p4 && p6) || (p4 && p6 && p8)) continue;
                    } else {
                        if ((p2 && p4 && p8) || (p2 && p6 && p8)) continue;
                    }
                    to_remove.push_back(static_cast<int>(idx));
                }
            }
            if (!to_remove.empty()) {
                changed = true;
                for (int idx : to_remove) skel[idx] = 0;
            }
            if (trace_cancelled(cancel_fn, cancel_user)) return 2;
        }
    }

    // Adjacencia 8-conectada sem atalhos diagonais redundantes (evita
    // criar ramificacoes falsas em curvas em escada).
    auto skeleton_neighbor = [&](int y, int x, int d) -> int {
        const int dy = DY[d];
        const int dx = DX[d];
        const int ny = y + dy;
        const int nx = x + dx;
        if (ny < 0 || ny >= H || nx < 0 || nx >= W) return -1;
        const int nb = ny * W + nx;
        if (!skel[nb]) return -1;
        if (dy != 0 && dx != 0) {
            if (skel[y * W + nx] || skel[ny * W + x]) return -1;
        }
        return nb;
    };
    std::vector<uint8_t> degree(N, 0);
    for (int y = 1; y < H - 1; ++y) {
        for (int x = 1; x < W - 1; ++x) {
            const int idx = y * W + x;
            if (!skel[idx]) continue;
            int deg = 0;
            for (int d = 0; d < 8; ++d) {
                if (skeleton_neighbor(y, x, d) >= 0) ++deg;
            }
            degree[idx] = static_cast<uint8_t>(deg);
        }
    }

    std::vector<uint8_t> used(N, 0);
    std::vector<uint8_t> covered(N, 0);
    const int det = std::max(0, std::min(100, detail));
    const double tolerance = 0.30 + (100 - det) * 0.040;
    const double min_length = std::max(
        1.5, det >= 90 ? 0.0 : (100 - det) * 0.055);

    auto emit_chain = [&](const std::vector<int> &chain, int closed) {
        if (chain.size() < 2) return;
        std::vector<Pt> raw;
        raw.reserve(chain.size());
        std::vector<float> widths;
        widths.reserve(chain.size());
        for (int idx : chain) {
            const int y = idx / W;
            const int x = idx - y * W;
            raw.push_back({x - 1, y - 1});
            widths.push_back(dist[idx]);
        }
        double length = 0.0;
        for (size_t i = 1; i < raw.size(); ++i) {
            const double dx = raw[i].x - raw[i - 1].x;
            const double dy = raw[i].y - raw[i - 1].y;
            length += std::sqrt(dx * dx + dy * dy);
        }
        if (length < min_length) return;
        std::sort(widths.begin(), widths.end());
        const double median = widths[widths.size() / 2];
        const double stroke = std::max(1.0, 2.0 * median - 0.5);
        std::vector<Pt> simplified = rdp_open(raw, tolerance);
        std::vector<Pt> cleaned;
        cleaned.reserve(simplified.size());
        for (const Pt &pt : simplified) {
            if (!cleaned.empty() && cleaned.back().x == pt.x &&
                cleaned.back().y == pt.y)
                continue;
            cleaned.push_back(pt);
        }
        simplified.swap(cleaned);
        if (closed && simplified.size() > 1) {
            if (simplified.front().x == simplified.back().x &&
                simplified.front().y == simplified.back().y)
                simplified.pop_back();
        }
        if (simplified.size() < (closed ? 3u : 2u)) return;
        double simplified_length = 0.0;
        for (size_t i = 1; i < simplified.size(); ++i) {
            const double dx = simplified[i].x - simplified[i - 1].x;
            const double dy = simplified[i].y - simplified[i - 1].y;
            simplified_length += std::sqrt(dx * dx + dy * dy);
        }
        // Esporo curto do afinamento (2 pontos e alguns pixels): ruido.
        if (!closed && simplified.size() == 2 && simplified_length < 4.0)
            return;
        if (closed && simplified_length < 2.0) return;
        out_paths.push_back({std::move(simplified), stroke, closed, color_rgb});
    };

    auto trace_chain = [&](int start, int first_neighbor, int first_dir,
                           std::vector<int> &chain) {
        chain.clear();
        chain.push_back(start);
        int cur = first_neighbor;
        int dir = first_dir;
        used[start] |= static_cast<uint8_t>(1u << dir);
        const int back_dir = skeleton_dir_index(-DY[dir], -DX[dir]);
        used[cur] |= static_cast<uint8_t>(1u << back_dir);
        chain.push_back(cur);
        int incoming_dy = DY[dir];
        int incoming_dx = DX[dir];
        size_t guard = 0;
        while (cur != start && guard++ < N) {
            const int cy = cur / W;
            const int cx = cur - cy * W;
            int next = -1;
            int ndir = -1;
            if (degree[cur] == 2) {
                for (int d = 0; d < 8; ++d) {
                    if (used[cur] & (1u << d)) continue;
                    const int nb = skeleton_neighbor(cy, cx, d);
                    if (nb < 0) continue;
                    next = nb;
                    ndir = d;
                    break;
                }
            } else if (degree[cur] >= 3) {
                // Em cruzamentos continua pelo caminho mais reto, unindo
                // os fragmentos que o afinamento separa na juncao.
                double best_score = 0.25;
                for (int d = 0; d < 8; ++d) {
                    if (used[cur] & (1u << d)) continue;
                    const int nb = skeleton_neighbor(cy, cx, d);
                    if (nb < 0) continue;
                    const double vlen = std::sqrt(
                        static_cast<double>(DY[d] * DY[d] + DX[d] * DX[d]));
                    const double ilen = std::sqrt(
                        static_cast<double>(incoming_dy * incoming_dy +
                                            incoming_dx * incoming_dx));
                    if (vlen <= 0.0 || ilen <= 0.0) continue;
                    const double score =
                        (incoming_dy * DY[d] + incoming_dx * DX[d]) /
                        (vlen * ilen);
                    if (score > best_score) {
                        best_score = score;
                        next = nb;
                        ndir = d;
                    }
                }
            }
            if (next < 0) break;
            used[cur] |= static_cast<uint8_t>(1u << ndir);
            const int rev = skeleton_dir_index(-DY[ndir], -DX[ndir]);
            used[next] |= static_cast<uint8_t>(1u << rev);
            incoming_dy = DY[ndir];
            incoming_dx = DX[ndir];
            cur = next;
            chain.push_back(cur);
        }
    };

    // Cadeias que comecam/terminam em extremidades ou cruzamentos.
    for (int y = 1; y < H - 1; ++y) {
        for (int x = 1; x < W - 1; ++x) {
            const int idx = y * W + x;
            if (!skel[idx] || degree[idx] == 2) continue;
            for (int d = 0; d < 8; ++d) {
                if (used[idx] & (1u << d)) continue;
                const int nb = skeleton_neighbor(y, x, d);
                if (nb < 0) continue;
                std::vector<int> chain;
                trace_chain(idx, nb, d, chain);
                for (int p : chain) covered[p] = 1;
                bool returns_to_start = chain.size() > 2 && chain.back() == idx;
                if (returns_to_start) chain.pop_back();
                emit_chain(chain, returns_to_start ? 1 : 0);
            }
        }
    }
    // Lacos fechados (todos os pixels com grau 2).
    for (int y = 1; y < H - 1; ++y) {
        for (int x = 1; x < W - 1; ++x) {
            const int idx = y * W + x;
            if (!skel[idx] || degree[idx] != 2 || covered[idx]) continue;
            bool started = false;
            for (int d = 0; d < 8; ++d) {
                if (used[idx] & (1u << d)) continue;
                const int nb = skeleton_neighbor(y, x, d);
                if (nb < 0) continue;
                std::vector<int> chain;
                trace_chain(idx, nb, d, chain);
                for (int p : chain) covered[p] = 1;
                if (chain.size() > 2 && chain.back() == idx) chain.pop_back();
                emit_chain(chain, 1);
                started = true;
                break;
            }
            if (!started) covered[idx] = 1;
        }
    }
    return 0;
}

static std::vector<Entry> build_centerline_palette(
    const std::vector<Entry> &entries, int max_colors) {
    if (entries.empty()) return {};
    std::vector<Entry> sorted = entries;
    std::sort(sorted.begin(), sorted.end(), [](const Entry &a, const Entry &b) {
        if (a.count != b.count) return a.count > b.count;
        if (a.r != b.r) return a.r < b.r;
        if (a.g != b.g) return a.g < b.g;
        return a.b < b.b;
    });
    uint64_t total = 0;
    for (const Entry &entry : sorted) total += entry.count;
    if (total == 0) return {};
    const int limit = std::max(2, std::min(64, max_colors));
    const uint64_t threshold = std::max<uint64_t>(
        1, static_cast<uint64_t>(total * 0.004));
    const int merge_sq = 32 * 32;
    auto near = [&](const std::vector<Entry> &seeds, const Entry &e) {
        for (const Entry &s : seeds) {
            const int dr = s.r - e.r;
            const int dg = s.g - e.g;
            const int db = s.b - e.b;
            if (dr * dr + dg * dg + db * db <= merge_sq) return true;
        }
        return false;
    };
    std::vector<Entry> seeds;
    for (const Entry &entry : sorted) {
        if (entry.count < threshold && !seeds.empty()) break;
        if (near(seeds, entry)) continue;
        if (static_cast<int>(seeds.size()) >= limit) break;
        seeds.push_back(entry);
    }
    if (seeds.empty()) seeds.push_back(sorted.front());
    uint64_t uncovered = 0;
    for (const Entry &entry : sorted) {
        if (!near(seeds, entry)) uncovered += entry.count;
    }
    if (seeds.size() >= static_cast<size_t>(limit) ||
        (uncovered * 100 <= total * 15)) {
        return seeds;
    }
    std::vector<Entry> remaining;
    for (const Entry &entry : sorted) {
        // Bin representativo: usa a cor quantizada do centro do cubo.
        if (near(seeds, entry)) continue;
        remaining.push_back(entry);
    }
    const int extra_limit = std::max(0, limit - static_cast<int>(seeds.size()));
    std::vector<Entry> extra = median_cut(remaining, extra_limit);
    for (const Entry &entry : extra) {
        if (!near(seeds, entry)) seeds.push_back(entry);
    }
    return seeds;
}

extern "C" int silkdraw_trace_centerline(
    const unsigned char *pixels, int width, int height, int has_alpha,
    int mode, int threshold, int remove_mode, int remove_rgb, int detail,
    int max_colors, TraceCancelFn cancel_fn, void *cancel_user,
    unsigned char **out_data, int *out_size) {
    if (!out_data || !out_size) return -1;
    *out_data = nullptr;
    *out_size = 0;
    if (!pixels || width <= 0 || height <= 0) return 1;
    const size_t total = static_cast<size_t>(width) * height;
    const uint32_t *src = reinterpret_cast<const uint32_t *>(pixels);

    int bg_r = 255, bg_g = 255, bg_b = 255;
    if (mode != 2) {
        if ((remove_mode == 2 || remove_mode == 3) && remove_rgb >= 0) {
            bg_r = (remove_rgb >> 16) & 255;
            bg_g = (remove_rgb >> 8) & 255;
            bg_b = remove_rgb & 255;
        } else {
            std::unordered_map<uint32_t, uint32_t> border_counts;
            const int step_x = std::max(1, width / 64);
            const int step_y = std::max(1, height / 64);
            std::vector<int> samples;
            for (int x = 0; x < width; x += step_x) {
                samples.push_back(x);
                samples.push_back((height - 1) * width + x);
            }
            for (int y = 0; y < height; y += step_y) {
                samples.push_back(y * width);
                samples.push_back(y * width + width - 1);
            }
            for (int pos : samples) {
                const uint32_t px = src[pos];
                if (has_alpha && ((px >> 24) & 255) < 128) continue;
                border_counts[px & 0xFFFFFFu]++;
            }
            uint32_t best_rgb = 0xFFFFFFu;
            uint32_t best_count = 0;
            for (const auto &item : border_counts) {
                if (item.second > best_count ||
                    (item.second == best_count && item.first < best_rgb)) {
                    best_count = item.second;
                    best_rgb = item.first;
                }
            }
            bg_r = (best_rgb >> 16) & 255;
            bg_g = (best_rgb >> 8) & 255;
            bg_b = best_rgb & 255;
        }
    }

    std::vector<uint8_t> mask(total, 0);
    std::vector<uint16_t> labels(total, 0xFFFF);
    std::vector<std::vector<int>> label_positions;
    std::vector<uint32_t> palette_rgb;
    if (mode == 2) {
        palette_rgb.push_back(0x000000u);
        label_positions.resize(1);
        for (size_t i = 0; i < total; ++i) {
            if ((i & 262143) == 0 && trace_cancelled(cancel_fn, cancel_user))
                return 2;
            const uint32_t px = src[i];
            if (has_alpha && ((px >> 24) & 255) < 128) continue;
            const int r = (px >> 16) & 255;
            const int g = (px >> 8) & 255;
            const int b = px & 255;
            const int lum = (r * 77 + g * 150 + b * 29) >> 8;
            if (lum < threshold) {
                mask[i] = 1;
                labels[i] = 0;
                label_positions[0].push_back(static_cast<int>(i));
            }
        }
    } else {
        struct BinAccum {
            uint32_t count = 0;
            uint64_t sr = 0, sg = 0, sb = 0;
        };
        std::unordered_map<uint32_t, BinAccum> bin_counts;
        for (size_t i = 0; i < total; ++i) {
            if ((i & 262143) == 0 && trace_cancelled(cancel_fn, cancel_user))
                return 2;
            const uint32_t px = src[i];
            if (has_alpha && ((px >> 24) & 255) < 128) continue;
            const int r = (px >> 16) & 255;
            const int g = (px >> 8) & 255;
            const int b = px & 255;
            const int dr = r - bg_r;
            const int dg = g - bg_g;
            const int db = b - bg_b;
            if (dr * dr + dg * dg + db * db <= 55 * 55) continue;
            mask[i] = 1;
            const uint32_t key = (static_cast<uint32_t>(r >> 3) << 10) |
                                 (static_cast<uint32_t>(g >> 3) << 5) |
                                 static_cast<uint32_t>(b >> 3);
            BinAccum &acc = bin_counts[key];
            acc.count++;
            acc.sr += static_cast<uint64_t>(r);
            acc.sg += static_cast<uint64_t>(g);
            acc.sb += static_cast<uint64_t>(b);
        }
        std::vector<Entry> entries;
        entries.reserve(bin_counts.size());
        for (const auto &item : bin_counts) {
            const BinAccum &acc = item.second;
            Entry e;
            e.count = acc.count;
            e.r = static_cast<int>(acc.sr / acc.count);
            e.g = static_cast<int>(acc.sg / acc.count);
            e.b = static_cast<int>(acc.sb / acc.count);
            entries.push_back(e);
        }
        std::vector<Entry> palette = build_centerline_palette(
            entries, std::max(2, std::min(64, max_colors)));
        if (palette.empty()) return 1;
        for (const Entry &entry : palette) {
            palette_rgb.push_back(
                (static_cast<uint32_t>(entry.r) << 16) |
                (static_cast<uint32_t>(entry.g) << 8) |
                static_cast<uint32_t>(entry.b));
        }
        // Absorve cores de antialiasing: um tom que fica entre o fundo e
        // uma cor forte da paleta e apenas a borda suavizada dela. Sem isso
        // a Linha central cria dezenas de tracos-fantasma finos ao redor
        // das letras/formas.
        std::vector<int> merge_target(palette_rgb.size());
        for (size_t i = 0; i < palette_rgb.size(); ++i)
            merge_target[i] = static_cast<int>(i);
        for (size_t i = 0; i < palette_rgb.size(); ++i) {
            const int cr = (palette_rgb[i] >> 16) & 255;
            const int cg = (palette_rgb[i] >> 8) & 255;
            const int cb = palette_rgb[i] & 255;
            int best = -1;
            double best_residual = 20.0;
            for (size_t j = 0; j < palette_rgb.size(); ++j) {
                if (i == j) continue;
                const int dr = ((palette_rgb[j] >> 16) & 255) - bg_r;
                const int dg = ((palette_rgb[j] >> 8) & 255) - bg_g;
                const int db = (palette_rgb[j] & 255) - bg_b;
                const double len2 = static_cast<double>(
                    dr * dr + dg * dg + db * db);
                if (len2 < 1.0) continue;
                const double t = ((cr - bg_r) * dr + (cg - bg_g) * dg +
                                  (cb - bg_b) * db) / len2;
                if (t < 0.12 || t > 0.88) continue;
                const double er = bg_r + t * dr - cr;
                const double eg = bg_g + t * dg - cg;
                const double eb = bg_b + t * db - cb;
                const double residual = std::sqrt(er * er + eg * eg + eb * eb);
                if (residual < best_residual) {
                    best_residual = residual;
                    best = static_cast<int>(j);
                }
            }
            if (best >= 0) merge_target[i] = best;
        }
        label_positions.resize(palette_rgb.size());
        std::vector<int16_t> bin_label(1 << 15, -2);
        for (size_t i = 0; i < total; ++i) {
            if ((i & 262143) == 0 && trace_cancelled(cancel_fn, cancel_user))
                return 2;
            if (!mask[i]) continue;
            const uint32_t px = src[i];
            const int r = (px >> 16) & 255;
            const int g = (px >> 8) & 255;
            const int b = px & 255;
            const uint32_t key = (static_cast<uint32_t>(r >> 3) << 10) |
                                 (static_cast<uint32_t>(g >> 3) << 5) |
                                 static_cast<uint32_t>(b >> 3);
            int idx = bin_label[key];
            if (idx == -2) {
                int best_dist = 1 << 30;
                int best = 0;
                for (size_t p = 0; p < palette_rgb.size(); ++p) {
                    const uint32_t prgb = palette_rgb[p];
                    const int pr = (prgb >> 16) & 255;
                    const int pg = (prgb >> 8) & 255;
                    const int pb = prgb & 255;
                    const int dist = color_dist_sq(r, g, b, pr, pg, pb);
                    if (dist < best_dist) {
                        best_dist = dist;
                        best = static_cast<int>(p);
                    }
                }
                idx = best;
                bin_label[key] = static_cast<int16_t>(idx);
            }
            while (merge_target[static_cast<size_t>(idx)] != idx) {
                idx = merge_target[static_cast<size_t>(idx)];
            }
            labels[i] = static_cast<uint16_t>(idx);
            label_positions[static_cast<size_t>(idx)].push_back(
                static_cast<int>(i));
        }
    }
    if (trace_cancelled(cancel_fn, cancel_user)) return 2;

    // Descarta clusters quase vazios (ruido) e processa cada cor presente.
    std::vector<int> active;
    const size_t min_pixels = std::max<size_t>(
        2, total / 2000);
    for (size_t idx = 0; idx < label_positions.size(); ++idx) {
        if (label_positions[idx].size() >= min_pixels)
            active.push_back(static_cast<int>(idx));
    }
    if (active.empty()) return 1;
    std::vector<uint8_t> cluster_mask(total, 0);
    std::vector<CenterPath> paths;
    for (int idx : active) {
        if (trace_cancelled(cancel_fn, cancel_user)) return 2;
        std::vector<int> &positions = label_positions[static_cast<size_t>(idx)];
        for (int pos : positions) cluster_mask[static_cast<size_t>(pos)] = 1;
        const int status = trace_centerline_mask(
            cluster_mask, width, height, detail, palette_rgb[idx],
            cancel_fn, cancel_user, paths);
        for (int pos : positions) cluster_mask[static_cast<size_t>(pos)] = 0;
        if (status == 2) return 2;
    }

    std::vector<uint8_t> out;
    out.reserve(4096);
    append_i32(out, 0x5344434C);  // "SDCL"
    append_i32(out, width);
    append_i32(out, height);
    append_i32(out, static_cast<int32_t>(palette_rgb[0]));
    append_i32(out, static_cast<int32_t>(paths.size()));
    for (const CenterPath &path : paths) {
        append_i32(out, path.closed);
        append_f64(out, path.width);
        append_i32(out, static_cast<int32_t>(path.color));
        append_i32(out, static_cast<int32_t>(path.points.size()));
        for (const Pt &pt : path.points) {
            append_f64(out, static_cast<double>(pt.x) + 0.5);
            append_f64(out, static_cast<double>(pt.y) + 0.5);
        }
    }
    const size_t size = out.size();
    unsigned char *buffer = static_cast<unsigned char *>(std::malloc(size));
    if (!buffer) return -1;
    std::memcpy(buffer, out.data(), size);
    *out_data = buffer;
    *out_size = static_cast<int>(size);
    return 0;
}

extern "C" int silkdraw_trace_polygons_ex2(
    const unsigned char *pixels, int width, int height, int has_alpha,
    int mode, int max_colors, int detail, int remove_mode,
    int threshold, int flat_colors, int merge_adjacent, int remove_rgb,
    TraceCancelFn cancel_fn, void *cancel_user,
    unsigned char **out_data, int *out_size) {
    return run_trace_native(pixels, width, height, has_alpha, mode,
                            max_colors, detail, remove_mode, threshold,
                            flat_colors, merge_adjacent, remove_rgb,
                            cancel_fn, cancel_user, out_data, out_size);
}

extern "C" int silkdraw_trace_polygons_ex(
    const unsigned char *pixels, int width, int height, int has_alpha,
    int mode, int max_colors, int detail, int remove_mode,
    int threshold, int flat_colors, int merge_adjacent, int remove_rgb,
    unsigned char **out_data, int *out_size) {
    return run_trace_native(pixels, width, height, has_alpha, mode,
                            max_colors, detail, remove_mode, threshold,
                            flat_colors, merge_adjacent, remove_rgb,
                            nullptr, nullptr, out_data, out_size);
}

extern "C" int silkdraw_trace_polygons(
    const unsigned char *pixels, int width, int height, int has_alpha,
    int mode, int max_colors, int detail, int remove_background,
    int threshold, int flat_colors, unsigned char **out_data, int *out_size) {
    return silkdraw_trace_polygons_ex(
        pixels, width, height, has_alpha, mode, max_colors, detail,
        remove_background ? 1 : 0, threshold, flat_colors, 0, -1,
        out_data, out_size);
}

extern "C" int silkdraw_cmyk_channels(
    const unsigned char *pixels, int width, int height, int has_alpha,
    unsigned char *out_c, unsigned char *out_m, unsigned char *out_y,
    unsigned char *out_k) {
    if (!pixels || !out_c || !out_m || !out_y || !out_k || width <= 0 || height <= 0)
        return -1;
    const size_t total = static_cast<size_t>(width) * height;
    const uint32_t *src = reinterpret_cast<const uint32_t *>(pixels);
    for (size_t i = 0; i < total; ++i) {
        const uint32_t px = src[i];
        int r = (px >> 16) & 255;
        int g = (px >> 8) & 255;
        int b = px & 255;
        if (has_alpha) {
            const int a = (px >> 24) & 255;
            r = (r * a + 255 * (255 - a)) / 255;
            g = (g * a + 255 * (255 - a)) / 255;
            b = (b * a + 255 * (255 - a)) / 255;
        }
        const int maxc = std::max(r, std::max(g, b));
        int c = 0, m = 0, y = 0;
        const int k = 255 - maxc;
        if (maxc > 0) {
            c = (maxc - r) * 255 / maxc;
            m = (maxc - g) * 255 / maxc;
            y = (maxc - b) * 255 / maxc;
        }
        out_c[i] = static_cast<unsigned char>(255 - c);
        out_m[i] = static_cast<unsigned char>(255 - m);
        out_y[i] = static_cast<unsigned char>(255 - y);
        out_k[i] = static_cast<unsigned char>(255 - k);
    }
    return 0;
}

extern "C" void silkdraw_trace_free(unsigned char *data) {
    if (data) std::free(data);
}
