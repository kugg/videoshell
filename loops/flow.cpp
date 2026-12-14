// SPDX-License-Identifier: GPL-3.0-only
// Bidirectional flow transition, after luluxxxxx/video-loops (see notices).
// Reworked as an RGB24 stream filter: one interleaved pair in, one frame out.
#include <opencv2/optflow.hpp>
#include <opencv2/video/tracking.hpp>
#include <opencv2/imgproc.hpp>
#include <charconv>
#include <cstdio>
#include <stdexcept>
#include <string_view>

static int positive(std::string_view text, int limit) {
    int number = 0;
    auto end = text.data() + text.size();
    auto result = std::from_chars(text.data(), end, number);
    if (result.ec != std::errc{} || result.ptr != end || number < 1 || number > limit)
        throw std::invalid_argument("invalid dimension or transition length");
    return number;
}

static cv::Mat warp(const cv::Mat& image, const cv::Mat& from, const cv::Mat& to,
                    float weight, cv::DenseOpticalFlow& flow) {
    cv::Mat field, result;
    flow.calc(from, to, field);
    // remap asks where to sample, while the field describes forward motion.
    for (int y = 0; y < field.rows; ++y) {
        auto* row = field.ptr<cv::Vec2f>(y);
        for (int x = 0; x < field.cols; ++x)
            row[x] = cv::Vec2f(x, y) - weight * row[x];
    }
    cv::remap(image, result, field, cv::noArray(), cv::INTER_CUBIC, cv::BORDER_REPLICATE);
    return result;
}

int main(int argc, char** argv) try {
    if (argc == 2 && std::string_view(argv[1]) == "--version") {
        std::printf("OpenCV %s (optflow)\n", CV_VERSION);
        return 0;
    }
    if (argc != 5) throw std::invalid_argument("usage: vs-flow W H PAIRS deepflow|farneback|blend");
    const int w = positive(argv[1], 8192), h = positive(argv[2], 8192);
    const int pairs = positive(argv[3], 4096);
    if (w*h > 16777216) throw std::invalid_argument("frame too large");
    std::string_view method(argv[4]);
    cv::Ptr<cv::DenseOpticalFlow> flow;
    if (method == "deepflow") flow = cv::optflow::createOptFlow_DeepFlow();
    else if (method == "farneback") flow = cv::FarnebackOpticalFlow::create();
    else if (method != "blend") throw std::invalid_argument("unknown flow method");
    cv::setNumThreads(2);
    cv::Mat tail(h,w,CV_8UC3), head(h,w,CV_8UC3), a, b, out;
    const size_t bytes = tail.total()*tail.elemSize();
    for (int i = 0; i < pairs; ++i) {
        if (std::fread(tail.data,1,bytes,stdin) != bytes || std::fread(head.data,1,bytes,stdin) != bytes)
            throw std::runtime_error("incomplete frame pair");
        const float t = float(i)/pairs;
        if (flow && i) {
            cv::cvtColor(tail, a, cv::COLOR_RGB2GRAY);
            cv::cvtColor(head, b, cv::COLOR_RGB2GRAY);
            auto left = warp(tail, a, b, t, *flow);
            auto right = warp(head, b, a, 1-t, *flow);
            cv::addWeighted(left, 1-t, right, t, 0, out);
        } else cv::addWeighted(tail, 1-t, head, t, 0, out);
        if (std::fwrite(out.data,1,bytes,stdout) != bytes || std::fflush(stdout))
            throw std::runtime_error("output stream failed");
    }
    return 0;
} catch (const std::exception& e) {
    std::fprintf(stderr, "vs-flow: %s\n", e.what());
    return 1;
}
