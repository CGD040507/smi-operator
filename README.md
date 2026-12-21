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
| 2.1–2.3 | [合成记录标定、地震层位解释与断层解释](references/tie-interpret.md) |
| 2.4–2.6 | [速度场建立、构造图分析与敏感地震属性分析](references/maps-attributes.md) |
| 2.7 | [岩石物理分析、谱模拟反演、波形指示反演与成果对比](references/inversion.md) |

## 验证范围

已在 SMI 4.5 上测试窗口识别、菜单展开与收起、窗口截图。剖面拾取、拖动标定及反演计算需要在目标工区中逐步核验。操作画布时，SMI 窗口须位于前台且目标点无遮挡。
