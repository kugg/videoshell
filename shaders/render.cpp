// SPDX-License-Identifier: GPL-3.0-only
// macOS offscreen renderer: no window, GLFW, or temporary RGB sequences.
#include <OpenGL/OpenGL.h>
#include <OpenGL/gl3.h>
#include <opencv2/imgproc.hpp>
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

static void check(CGLError err) {
    if (err != kCGLNoError) throw std::runtime_error(CGLErrorString(err));
}

static GLuint compile(GLenum type, const std::string& code) {
    auto shader = glCreateShader(type);
    auto text = code.c_str();
    glShaderSource(shader, 1, &text, nullptr);
    glCompileShader(shader);
    GLint good = 0;
    glGetShaderiv(shader, GL_COMPILE_STATUS, &good);
    if (!good) {
        char log[4096] = {};
        glGetShaderInfoLog(shader, sizeof(log), nullptr, log);
        throw std::runtime_error(std::string("compile failed: ") + log);
    }
    return shader;
}

static void uniform(GLuint program, const char* name, float value) {
    glUniform1f(glGetUniformLocation(program, name), value);
}

// Store signed distance in units of viewport height. The logo is sampled once,
// so the cost is independent of the number of animation frames.
static void upload_distance(GLuint program, unsigned char* pixels, int w, int h) {
    cv::Mat rgba(h, w, CV_8UC4, pixels), alpha, mask, inside, outside;
    cv::extractChannel(rgba, alpha, 3);
    cv::threshold(alpha, mask, 127, 255, cv::THRESH_BINARY);
    if (!cv::countNonZero(mask)) throw std::runtime_error("empty logo mask");
    cv::copyMakeBorder(mask, mask, 1,1,1,1,cv::BORDER_CONSTANT,0);
    cv::distanceTransform(mask, inside, cv::DIST_L2, cv::DIST_MASK_PRECISE);
    cv::distanceTransform(~mask, outside, cv::DIST_L2, cv::DIST_MASK_PRECISE);
    cv::Mat sdf = (outside-inside)/h;
    auto content = sdf(cv::Rect(1,1,w,h)).clone();
    GLuint tex;
    glGenTextures(1,&tex);
    glActiveTexture(GL_TEXTURE1);
    glBindTexture(GL_TEXTURE_2D, tex);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    glTexImage2D(GL_TEXTURE_2D,0,GL_R32F,w,h,0,GL_RED,GL_FLOAT,content.data);
    glUniform1i(glGetUniformLocation(program, "u_distance"), 1);
    glActiveTexture(GL_TEXTURE0);
}

int main(int argc, char** argv) try {
    if (argc == 2 && std::string(argv[1]) == "--version") {
        std::puts("vs-gl 0.1 (CGL)");
        return 0;
    }
    if (argc != 7) throw std::invalid_argument("usage: vs-gl file.frag W H FPS COUNT none|image|video");
    const int w = std::stoi(argv[2]), h = std::stoi(argv[3]), n = std::stoi(argv[5]);
    const double fps = std::stod(argv[4]);
    const std::string mode(argv[6]);
    if (w < 1 || h < 1 || w > 8192 || h > 8192 || w*h > 16777216 || n < 1 || n > 1000000 ||
        !std::isfinite(fps) || fps <= 0 || (mode != "none" && mode != "image" && mode != "video"))
        throw std::invalid_argument("invalid render options");
    std::ifstream input(argv[1]);
    if (!input) throw std::runtime_error("cannot open shader");
    std::ostringstream fragment;
    fragment << input.rdbuf();
    CGLPixelFormatAttribute attributes[] = {kCGLPFAOpenGLProfile,
        CGLPixelFormatAttribute(kCGLOGLPVersion_3_2_Core), CGLPixelFormatAttribute(0)};
    CGLPixelFormatObj format = nullptr;
    GLint formats = 0;
    check(CGLChoosePixelFormat(attributes, &format, &formats));
    if (!format) throw std::runtime_error("OpenGL core is unavailable");
    CGLContextObj ctx = nullptr;
    check(CGLCreateContext(format, nullptr, &ctx));
    CGLReleasePixelFormat(format);
    check(CGLSetCurrentContext(ctx));
    GLuint program = glCreateProgram();
    glAttachShader(program, compile(GL_VERTEX_SHADER, R"(#version 330 core
        void main() {
            vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2);
            gl_Position = vec4(p*2.-1.,0.,1.);
        })"));
    glAttachShader(program, compile(GL_FRAGMENT_SHADER, fragment.str()));
    glLinkProgram(program);
    GLint linked = 0;
    glGetProgramiv(program, GL_LINK_STATUS, &linked);
    if (!linked) {
        char msg[2048] = {};
        glGetProgramInfoLog(program, sizeof(msg), nullptr, msg);
        throw std::runtime_error(std::string("link failed: ") + msg);
    }
    glUseProgram(program);
    GLuint vao, target, color, texture;
    glGenVertexArrays(1, &vao);
    glBindVertexArray(vao);
    glGenFramebuffers(1, &target);
    glBindFramebuffer(GL_FRAMEBUFFER, target);
    glGenRenderbuffers(1, &color);
    glBindRenderbuffer(GL_RENDERBUFFER, color);
    glRenderbufferStorage(GL_RENDERBUFFER, GL_RGBA8, w, h);
    glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_RENDERBUFFER, color);
    if (glCheckFramebufferStatus(GL_FRAMEBUFFER) != GL_FRAMEBUFFER_COMPLETE)
        throw std::runtime_error("framebuffer incomplete");
    glViewport(0,0,w,h);
    glDisable(GL_DITHER);
    glUniform2f(glGetUniformLocation(program, "u_resolution"), w, h);
    glGenTextures(1, &texture);
    glBindTexture(GL_TEXTURE_2D, texture);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    glUniform1i(glGetUniformLocation(program, "u_tex0"), 0);
    std::vector<unsigned char> data(4*w*h);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, w,h,0, GL_RGBA,GL_UNSIGNED_BYTE, data.data());
    for (int i = 0; i < n; ++i) {
        if (mode == "video" || (mode == "image" && !i)) {
            if (std::fread(data.data(), 1, data.size(), stdin) != data.size())
                throw std::runtime_error("short input texture");
            glTexSubImage2D(GL_TEXTURE_2D, 0,0,0,w,h, GL_RGBA,GL_UNSIGNED_BYTE,data.data());
            if (mode == "image") upload_distance(program, data.data(), w, h);
        }
        uniform(program, "u_time", float(i / fps));
        uniform(program, "u_phase", float(i) / n);
        glClearColor(0,0,0,0);
        glClear(GL_COLOR_BUFFER_BIT);
        glDrawArrays(GL_TRIANGLES, 0, 3);
        glReadPixels(0,0,w,h,GL_RGBA,GL_UNSIGNED_BYTE,data.data());
        if (glGetError() != GL_NO_ERROR) throw std::runtime_error("OpenGL draw failed");
        if (std::fwrite(data.data(),1,data.size(),stdout) != data.size())
            throw std::runtime_error("output stream failed");
    }
    check(CGLSetCurrentContext(nullptr));
    CGLReleaseContext(ctx);
    return std::fflush(stdout) != 0;
} catch (const std::exception& e) {
    std::fprintf(stderr, "vs-gl: %s\n", e.what());
    return 1;
}
