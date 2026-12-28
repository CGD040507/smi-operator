# SMI 操作大师

用于 Windows 版 Pegete SMI 4.5 的中文 Codex 技能。可按实验章节讲解操作、核对工区数据，并通过 Windows UI Automation 和窗口截图操作 SMI。

[下载技能包](https://github.com/CGD040507/smi-operator/raw/refs/heads/main/smi-operator.zip) · [查看技能入口](SKILL.md) · [本机操控说明](references/desktop.md)

## 安装与调用

1. 下载上方的 `smi-operator.zip` 并解压。把其中的 `smi-operator` 文件夹放到 `%USERPROFILE%\.codex\skills\`，确认入口为 `%USERPROFILE%\.codex\skills\smi-operator\SKILL.md`。
2. 在可操作 Windows 桌面的 Codex 会话中调用 `$smi-operator`。实操需要本机已安装且可运行的 SMI、对应模块的使用权限和实验数据。画布脚本还需要 Python 和支持按窗口句柄截图的 Pillow。
3. 先用自己的安装路径、数据目录与测网参数核对环境。文档中的井名、目录、道头字节和层位对应来自特定教学数据包。SMI 软件、商业手册和原始工区数据需自行准备。

可以从一次只读检查开始。

> 使用 $smi-operator 检查当前 SMI 工区的测网、井位、曲线与分层，列出做合成记录标定前还缺哪些资料。

## 课设实验

| 章节 | 内容与操作说明 |
| --- | --- |
| 准备 | [建工区、导入数据、检查 SEG-Y 与井资料](references/course-data.md) |
| 2.1 | [井震标定与剖面拾取](references/tie-interpret.md) |
| 2.2 | [4×4 层位加密、黑色波峰追踪、跳点修复与闭合检查](references/horizon-tracking.md) |
| 2.3 | [沿层断裂增强、8×8 断层追踪、穿层检查与断层棒导入](references/fault-tracking.md) |
| 2.4–2.6 | [速度场建立、构造图分析与敏感地震属性分析](references/maps-attributes.md) |
| 2.7 | [岩石物理分析、谱模拟反演、波形指示反演与成果对比](references/inversion.md) |

## 层位和断层模块

计算脚本使用 Python 3.11 或更高版本。在解压后的技能目录中执行以下命令，查看参数。

```powershell
python -m pip install numpy scipy Pillow
python scripts/horizon_track.py --help
python scripts/fault_track.py --help
```

- [层位配置示例](references/horizon-example.json) 支持检查、加密和修复。按工区实际极性设定黑峰，使用断块编号与锁定点保护断距和控制点。只有合并面时输出两向邻道预测差，独立闭合检查需要两套分开拾取的输入。
- [断层配置示例](references/fault-example.json) 支持预览、拟合和五列 DAT 回读。先在正交剖面核实断点，再调整控制和端点。派生棒的交会误差只反映几何一致性。
- 配置中的数组为数值型 NPY 文件。输入体按 L、T、时间排列，层位时间用毫秒。输出目录应在工区外，脚本不会改写原始解释。公开包不含真实工区、控制点或专用复现配置。

从源码仓库根目录可运行以下合成数据测试。测试在临时目录生成数据，无需启动 SMI。

```powershell
python -B tests/test_horizon.py .
python -B tests/test_fault.py .
```

## 验证范围

已在 SMI 4.5 上测试窗口识别、菜单展开与收起、窗口截图。剖面拾取、拖动标定及反演计算需要在目标工区中逐步核验。操作画布时，SMI 窗口须位于前台且目标点无遮挡。
