cmake_minimum_required(VERSION 3.16)
project(m110b_appc CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()
if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
  add_compile_options(-Wall -Wextra)
endif()

find_package(Threads REQUIRED)

# The receiver library (and the test-only transmitter / channel simulator it is tested with).
add_library(appc STATIC
  src/dsp.cpp
  src/wav.cpp
  src/fec.cpp
  src/tables.cpp
  src/appc_tx.cpp
  src/appc_rx.cpp
  src/channel.cpp)
target_include_directories(appc PUBLIC src)

add_executable(appc_rx tools/appc_rx.cpp)
target_link_libraries(appc_rx appc)
add_executable(appc_tx tools/appc_tx.cpp)
target_link_libraries(appc_tx appc)
add_executable(appc_sim tools/appc_sim.cpp)
target_link_libraries(appc_sim appc Threads::Threads)

enable_testing()
add_executable(test_appc tests/test_appc.cpp)
target_link_libraries(test_appc appc Threads::Threads)
add_test(NAME unit_and_loopback COMMAND test_appc)
add_test(NAME post_eom_acquisition COMMAND test_appc --post-eom)
