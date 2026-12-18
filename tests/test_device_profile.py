# tests/test_device_profile.py — 老设备档位：线程跟随核数、内存分档、未知内存保守

from yuanheng.device_profile import recommend, rest_seconds, retention_plan


def test_threads_follow_cores_and_cap():
    assert recommend({"cpu_count": 2, "ram_total_mb": 8192})["num_thread"] == 2
    assert recommend({"cpu_count": 4, "ram_total_mb": 16384})["num_thread"] == 4
    assert recommend({"cpu_count": 16, "ram_total_mb": 32768})["num_thread"] == 8


def test_memory_tiers_and_fit():
    low = recommend({"cpu_count": 4, "ram_total_mb": 4096}, footprint_mb=4280)
    assert (low["num_ctx"], low["keep_alive"], low["fits"]) == (1024, "5m", False)

    mid = recommend({"cpu_count": 4, "ram_total_mb": 8192}, footprint_mb=4280)
    assert (mid["num_ctx"], mid["keep_alive"], mid["fits"]) == (2048, "10m", True)

    high = recommend({"cpu_count": 8, "ram_total_mb": 32768})
    assert high["num_ctx"] == 4096 and high["fits"] is None


def test_unknown_memory_is_conservative():
    rec = recommend({"cpu_count": 4, "ram_total_mb": 0})

    assert (rec["num_ctx"], rec["keep_alive"]) == (2048, "10m")
    assert rec["fits"] is None


def test_rest_seconds_reacts_to_memory_and_first_token():
    assert rest_seconds(10) == 10
    assert rest_seconds(120) == 20
    assert rest_seconds(300) == 30

    # 内存紧张 +10，首块慢 +5
    assert rest_seconds(10, available_mb=1000) == 20
    assert rest_seconds(120, first_token_ms=3500) == 25
    assert rest_seconds(300, available_mb=1000, first_token_ms=3500) == 45


def test_retention_plan_warm_window_and_memory_guard():
    # 内存充足 + 短回答 + 首块快 → 保留（温启动）
    warm = retention_plan(10, available_mb=6000, footprint_mb=4280, first_token_ms=320)
    assert (warm["action"], warm["sleep_s"]) == ("keep", 2)

    # 常驻超过可用内存 80% → 必须卸载
    tight = retention_plan(10, available_mb=1000, footprint_mb=4280, first_token_ms=320)
    assert tight["action"] == "unload"

    # 长回答 → 卸载
    long_answer = retention_plan(300, available_mb=6000, footprint_mb=4280)
    assert long_answer["action"] == "unload"
