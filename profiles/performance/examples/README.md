# 示例说明

所有示例均为原创合成数据，不包含任何真实系统、客户或生产信息；示例阈值不是用户 SLA，也不是行业标准。

## 直接运行

```bash
cd ..
python check.py --root examples/baseline --json
python check.py --root examples/acceptance --json
python check.py --root examples/fail-averaged-percentiles --json
python check.py --root examples/fail-dropped-iterations --json
python check.py --root examples/fail-loadgen-saturated --json
python check.py --root examples/fail-missing-baseline --json
python check.py --root examples/not-applicable --json
```

## 本地合成脚本（不发起负载）

```bash
python examples/run_local_synthetic.py
```

该脚本只复制 `examples/baseline` 到临时目录，运行 `check.py`，再故意收紧阈值演示失败；不启动服务、不访问网络、不生成真实负载。

## k6 模板（不自动执行）

`k6-smoke.template.js` 是本地/受控环境的冒烟测试模板，使用开放到达率模型、业务检查、阈值和 `dropped_iterations` 断言。它不会被 `check.py` 或 `test_check.py` 执行；使用前请替换 `BASE_URL` 和阈值，并确认环境隔离、非生产、非大规模压测。
