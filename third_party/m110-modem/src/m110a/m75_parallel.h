// Independent ranges of the 75 bps constant-modulus retry.
#ifndef M110A_M75_PARALLEL_H
#define M110A_M75_PARALLEL_H

#include <algorithm>
#include <future>
#include <thread>
#include <vector>

namespace m110a {
namespace m75 {
namespace detail {

template<class F>
void ranges(long first, long last, F run) {
    const long workers = std::min<long>({8, std::thread::hardware_concurrency(), last - first});
    std::vector<std::future<void>> jobs;
    long from = first;
    for (long i = 1; i < workers; i++) {
        const long to = first + (last - first) * i / workers;
        jobs.push_back(std::async(run, from, to));
        from = to;
    }
    run(from, last);
    for (auto& job : jobs) job.get();
}

}  // namespace detail
}  // namespace m75
}  // namespace m110a

#endif
