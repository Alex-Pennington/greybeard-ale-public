# gale-tx's 110A writer, m110a_tx_file, as build.sh builds it: this file's source against the
# vendored modem's API (third_party/m110-modem), with build.sh's flags. A station map builds it with
#   make greybeard-ale cmake tools/m110a_tx build/m110a-tx m110a_tx_file
cmake_minimum_required(VERSION 3.16)
project(m110a_tx_file CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
  set(CMAKE_BUILD_TYPE Release CACHE STRING "Build type" FORCE)
endif()
set(CMAKE_CXX_FLAGS_RELEASE "-O2")

find_package(Threads REQUIRED)
set(M ${CMAKE_CURRENT_SOURCE_DIR}/../../third_party/m110-modem)

add_executable(m110a_tx_file m110a_tx_file.cpp ${M}/api/modem_tx.cpp ${M}/api/modem_rx.cpp)
target_compile_definitions(m110a_tx_file PRIVATE _USE_MATH_DEFINES)
target_include_directories(m110a_tx_file PRIVATE ${M} ${M}/src)
target_link_libraries(m110a_tx_file PRIVATE Threads::Threads)
