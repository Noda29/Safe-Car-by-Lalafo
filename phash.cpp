#include <opencv2/opencv.hpp>
#include <algorithm>
#include <cstdint>
#include <iomanip>
#include <iostream>
#include <vector>

using namespace std;
using namespace cv;

int main(int argc, char** argv) {
    if (argc < 2) {
        cerr << "Usage: ./phash <image_path>\n";
        return 1;
    }

    //make picture gray
    Mat gray = imread(argv[1], IMREAD_GRAYSCALE);
    if (gray.empty()) {
        cerr << "Error: cannot read image\n";
        return 1;
    }

    //resize to 32*32 and change to float
    Mat resized, float_img, dct_img;
    resize(gray, resized, Size(32, 32), 0, 0, INTER_AREA);
    resized.convertTo(float_img, CV_32F);

    //using DCT (Discrete Cosine Transform)
    dct(float_img, dct_img);

    //takes 64 values from 8*8 rectangle in the left up angle
    vector<float> vals;
    vals.reserve(64);
    for (int r = 0; r < 8; ++r) {
        for (int c = 0; c < 8; ++c) {
            vals.push_back(dct_img.at<float>(r, c));
        }
    }

    //finds median (without first element [0,0])
    vector<float> for_median(vals.begin() + 1, vals.end());
    nth_element(for_median.begin(), for_median.begin() + 31, for_median.end());
    float median = for_median[31];

    //creating 64-bits hash: 1 if more than median, else 0
    uint64_t hash = 0;
    for (int i = 0; i < 64; ++i) {
        if (vals[i] > median) {
            hash |= (1ULL << (63 - i));
        }
    }

    //printing 16 hex-characters с ведущими нулями
    cout << hex << setfill('0') << setw(16) << hash << "\n";
    return 0;
}
