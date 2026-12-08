# CABO 部署与使用说明

## 1. 环境准备

推荐部署方式：

- Linux 服务器：运行服务端、AI 自动对战、统计、评分和匹配验证。
- Windows 客户端：运行 Pygame 图形客户端。

安装依赖：

```bash
# Linux 服务端
python -m pip install websockets
```

```powershell
# Windows 客户端
python -m pip install pygame websockets
```

## 2. 启动服务端

在服务器项目根目录运行：

```bash
python -m server.main --host 0.0.0.0 --port 8765 --record-dir records
```

说明：

- `--host 0.0.0.0`：允许其他电脑连接。
- `--port 8765`：服务端口。
- `--record-dir records`：对局记录目录。

如果使用云服务器或防火墙，需要放行端口：

```bash
sudo ufw allow 8765/tcp
```

本机测试可用：

```powershell
python -m server.main --host 127.0.0.1 --port 8765 --record-dir records
```

## 3. 启动客户端

在 Windows 项目根目录运行：

```powershell
python -m client.main
```

连接界面填写：

- 服务器地址：Linux 服务器 IP、域名，或本机测试时填 `127.0.0.1`。
- 端口：默认 `8765`。
- 名字：玩家昵称。

第一个进入房间的玩家是房主。房主可以添加 AI、移除 AI、开始游戏和返回大厅。

## 4. 对局记录

每场游戏会在服务端记录目录生成：

```text
records/game_<记录编号>.json
```

记录内容只包含局内事件，例如发牌、摸牌、换牌、配对、技能、CABO、洗牌、结算和游戏结束。记录包含隐藏牌面信息，应作为服务端数据保存。

## 5. 对局重放

客户端主界面已集成重放入口：

1. 运行 `python -m client.main`。
2. 在“对局记录重放”输入框填写 `game_*.json` 路径。
3. 点击“重放记录”。

也可以直接命令行重放：

```powershell
python -m client.replay records/auto/game_xxxxxxxxxxxx.json
```

快捷键：

- `Space`：暂停或继续。
- `Left` / `Right`：前后单步。
- `+` / `-`：调整速度。
- `Home` / `End`：跳到开头或结尾。
- `Esc`：退出重放。

## 6. AI 自动对战

运行一批 AI 对局：

```bash
python -m server.auto_battle --games 10 --rounds 5 --players easy,medium,hard,expert --record-dir records/auto --seed 1 --summary-file records/auto/summary.json
```

常用参数：

- `--games`：对局场数。
- `--rounds`：每场运行局数。
- `--players`：2 到 4 个 AI 难度，支持 `easy`、`medium`、`hard`、`expert`。
- `--record-dir`：记录输出目录。
- `--seed`：随机种子。
- `--max-round-actions`：单局动作上限，超出后强制 CABO。

快速测试示例：

```bash
python -m server.auto_battle --games 1 --rounds 1 --players easy,medium,hard,expert --record-dir records/test --seed 1 --max-round-actions 30
```

## 7. 统计与评分

统计对局记录：

```bash
python -m server.stats records/auto --output records/auto/stats.json
```

生成评分：

```bash
python -m server.rating records/auto --output records/auto/rating.json
```

评分依据包括胜率、平均分、CABO 成功/失败、配对成功率和技能使用等指标。

## 8. AI 标定

用于检查不同难度 AI 的评分排序是否符合预期：

```bash
python -m server.calibrate_ai --games 30 --rounds 5 --players easy,medium,hard,expert --output-dir records/calibration --seed 1
```

输出目录包含：

- `summary.json`
- `stats.json`
- `rating.json`
- `calibration.json`

## 9. 四人匹配验证

图形化窗口：

```bash
python -m server.matchmaking_gui
```

窗口中可输入 AI 总数、迭代次数、每桌对局数、局数、输出目录等参数。AI 群体可选择“随机生成各难度数量”，也可指定 `easy`、`medium`、`hard`、`expert` 的数量。点击“开始实验”后，迭代过程中显示进度条；每次迭代结束后会刷新表格和可视化曲线。

推荐使用 48 AI 群体验证：

```bash
python -m server.validate_population_matchmaking --agents 48 --iterations 8 --games-per-table 2 --rounds 5 --output-dir records/population_match_validation --seed 1
```

快速调试版本：

```bash
python -m server.validate_population_matchmaking --agents 16 --iterations 3 --games-per-table 1 --rounds 2 --output-dir records/population_match_validation_debug --seed 1 --max-round-actions 40
```

输出：

- `population_validation.json`
- `population_validation.html`
- `records/` 下的对局记录

HTML 文件可直接在浏览器打开，用于查看胜率、评分和桌内评分跨度变化。

## 10. 客户端查看服务器分析

先在服务器端生成标定结果：

```bash
python -m server.calibrate_ai --games 30 --rounds 5 --players easy,medium,hard,expert --output-dir records/calibration --seed 1
```

再启动服务端：

```bash
python -m server.main --host 0.0.0.0 --port 8765 --record-dir records
```

客户端进入大厅后点击“刷新服务器分析”，会显示：

- AI 标定排序。
- AI 难度评分。
- 推荐匹配结果。

## 11. 常见问题

客户端无法连接：

- 确认服务端已启动。
- 确认 IP 和端口填写正确。
- 确认 Linux 防火墙或云服务器安全组已放行端口。
- 如果服务端使用 `127.0.0.1` 启动，只能本机连接；局域网或公网应使用 `0.0.0.0`。

重放文件打不开：

- 确认路径指向 `game_*.json`。
- 确认客户端机器能访问该文件。
- 服务器上的记录需要先复制到客户端本地，或使用共享目录。

客户端中文全部显示为方块：

- 原因是 pygame 2.6.1 在读取 Windows 字体注册表时，遇到非字符串值会抛出 `TypeError`，`SysFont` 整体失效，客户端退回内置字体（不含中文字形）。
- 客户端已改为直接加载系统里的中文字体文件（微软雅黑、黑体、宋体等），不再依赖字体注册表。
- 也可以把字体文件（`.ttf` / `.ttc` / `.otf`）放到 `resources/fonts/`，或用环境变量 `CABO_FONT_FILE` 指定字体路径。

AI 实验耗时较长：

- 降低 `--iterations`。
- 降低 `--games-per-table`。
- 降低 `--rounds`。
- 降低 `--max-round-actions`。
