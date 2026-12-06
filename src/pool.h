// SPDX-License-Identifier: GPL-3.0-or-later
// Fixed thread pool: run(tasks) runs every task on the workers and returns when all are done.

#pragma once

#include <cerrno>
#include <condition_variable>
#include <functional>
#include <mutex>
#include <sys/resource.h>
#include <thread>
#include <unistd.h>
#include <vector>

namespace gale {

class Pool {
public:
    // nice > 0: the workers run at that niceness (Linux: per thread), below the caller's.
    explicit Pool(unsigned n, int nice = 0) {
        if (n == 0) n = 1;
        for (unsigned i = 0; i < n; ++i)
            threads_.emplace_back([this, nice] {
                if (nice > 0) lower_priority(nice);
                loop();
            });
    }
    // The calling thread's niceness, raised by nice (Linux: setpriority on a thread id
    // applies to that thread alone). Best effort.
    static void lower_priority(int nice) {
        const id_t tid = static_cast<id_t>(::gettid());
        errno = 0;
        const int now = ::getpriority(PRIO_PROCESS, tid);
        if (errno == 0) ::setpriority(PRIO_PROCESS, tid, now + nice);
    }
    ~Pool() {
        { std::lock_guard<std::mutex> lk(m_); stop_ = true; }
        cv_.notify_all();
        for (auto& t : threads_) t.join();
    }
    // One run at a time: callers on other threads (an engine's connections) take turns.
    void run(std::vector<std::function<void()>>& tasks) {
        std::lock_guard<std::mutex> one(run_m_);
        std::unique_lock<std::mutex> lk(m_);
        tasks_ = &tasks;
        next_ = 0;
        left_ = tasks.size();
        cv_.notify_all();
        done_cv_.wait(lk, [&] { return left_ == 0; });
        tasks_ = nullptr;
    }

private:
    void loop() {
        std::unique_lock<std::mutex> lk(m_);
        for (;;) {
            cv_.wait(lk, [&] { return stop_ || (tasks_ && next_ < tasks_->size()); });
            if (stop_) return;
            auto& t = (*tasks_)[next_++];
            lk.unlock();
            t();
            lk.lock();
            if (--left_ == 0) done_cv_.notify_all();
        }
    }
    std::vector<std::thread> threads_;
    std::mutex run_m_, m_;
    std::condition_variable cv_, done_cv_;
    std::vector<std::function<void()>>* tasks_ = nullptr;
    size_t next_ = 0, left_ = 0;
    bool stop_ = false;
};

}  // namespace gale
