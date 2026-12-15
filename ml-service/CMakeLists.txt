cmake_minimum_required(VERSION 3.10)
project(phash CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

find_package(OpenCV REQUIRED COMPONENTS core imgproc imgcodecs)

add_executable(phash phash.cpp)
target_link_libraries(phash PRIVATE ${OpenCV_LIBS})
