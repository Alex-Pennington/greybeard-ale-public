# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic settings for the shipped deployment templates, including isolated test runs."""

CONFIG = {
    "repo_dir": "/example/repos",
    "suite_url": "https://example.invalid/suite.git",
    "core_archive": "example.invalid:/example/core",
    "worker_host": "worker.example.invalid",
    "bin_from": "decoder.example.invalid",
    "store": "fixture:radio",
    "wwv": "~/example/build/wwv_live",
    "gangleri_user": "stationa",
    "har_user": "stationb",
    "gangleri_bin": "stationa-bin",
    "har_bin": "stationb-bin",
}

for station in ("gangleri", "har"):
    path = "~/.local/share/greybeard-ale/private/rx-sched/gale-rx.conf"
    CONFIG[station + "_recording"] = (f"key {path} recorded-decode-worker no\n"
                                     f"key {path} recorded-decode-services example")
