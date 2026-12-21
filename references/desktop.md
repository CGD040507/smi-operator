# 在本机直接操控 SMI

本机已核对的启动器为 `D:\APP\SMI4.5_X64_FULL_new\Pegete.SMI.exe`，启动后有窗口的进程位于其 `bin\Pegete.SMI.exe`。验收时标题为“地震波形指示反演 V4.5（企业试用版）”。工区和许可状态会影响按钮可用性。先找运行中的窗口，只在未运行时从该安装目录启动。跨机器时重新定位安装路径。

## 菜单、表单和任务管理

在交互登录用户所在的 Windows 桌面会话执行。无桌面访问的文件沙箱可能看到空窗口列表，按宿主机制申请本次 SMI 桌面操作权限。本技能自带的 PowerShell 脚本使用系统 UI Automation；无需运行 Orca。菜单、按钮和字段尽量走此路径。

以下为 PowerShell 示例，工作目录设为本技能目录。先执行前两行，按返回的标题、路径和当前任务选择窗口；多个窗口时也可选择当前子窗口或文件对话框。

```powershell
$ui = Join-Path $PWD 'scripts/smi-ui.ps1'
& $ui Windows | Format-List
$main = @(& $ui Windows | Where-Object Title -like '*地震波形指示反演*V4.5*')
if ($main.Count -ne 1) { throw '需从窗口列表选择当前工区窗口' }
$h = $main[0].Handle
& $ui Tree -Handle $h -Type MenuItem | Format-Table Name,Id,Enabled
& $ui Expand -Handle $h -Id mFile
& $ui Tree -Handle $h -Type MenuItem | Format-Table Name,Id,Key,Enabled
& $ui Collapse -Handle $h -Id mFile
```

- 每个动作重新查找当前控件。使用本轮看到的 Id、精确 Name 或 Key，必要时加 Type。只有唯一、可用且可见的目标可操作。菜单有时会出现同名文本和菜单项，应选支持 ExpandCollapse/Invoke 的 MenuItem。如果渲染了两个同名对象，按 Key 区分并在窗口变化后重新读取。
- 子菜单用 Expand，执行命令用 Invoke，选中列表项用 Select，复选框用 Toggle，编辑框用 SetValue 及 `-Value '内容'`。Tree 可查看 Value、Enabled 与 Patterns。切换工区、打开对话框或选项卡后重新列 Windows 并读取树；双击文件路径可用“文件名”字段及“打开”按钮代替。
- 对复选框、列表项和菜单先读 Tree 的 State 字段，分别返回勾选、选中及展开状态。每次写入后读取实际表单、预览或对象。菜单展开成功以子项出现为准，提交成功以任务状态和输出对象为准。
- 本机实测“文件”是 mFile，展开可见“新建工区...”和“Segy文件浏览”。主菜单还可发现 mVelocity、mInterpretation、mFrameModel 与 mPoststackInversion。只把已观察到的 Id 当作定位线索，具体对话框随模块和版本变化。

## 自绘地震剖面与截图

拾取层位、断层、漂移及拉伸多在自绘区域完成。Windows 原生控件树通常只到画布层。使用随附的 `scripts/smi-canvas.py`；本机的 `python` 已有支持按 HWND 捕获的 Pillow。脚本检查目标进程名、窗口几何、命中位置和屏幕遮挡。只截 SMI 指定窗口，生成的 PNG 带有该窗口的几何信息。

```powershell
# $h 取自 Windows；输出用当前实验或临时目录中的新文件名。
$canvas = Join-Path $PWD 'scripts/smi-canvas.py'
$png = Join-Path $env:TEMP ('smi-' + [guid]::NewGuid() + '.png')
python $canvas capture $h $png
```

1. 用图片查看工具核对这张 PNG。依据刻度、井线和目标反射选择位置，坐标取**原图像素**，缩略预览需按原始宽高换算。先选对当前解释对象和模式，分辨清楚剖面绘图区、工具条与弹窗。
2. 在用户委托接管且 SMI 为前台时，执行 `python $canvas click $h $png $x $y`；同样支持 `double`、`right`，拖动用 `python $canvas drag $h $png $x1 $y1 $x2 $y2`。变量填入刚才截图实测的值。一次操作后截一张新图，核查实际点、线、对话框或时深变化。只对能可靠辨认的地质事件下点，遇到难辨区段转到相邻剖面交叉检查。
3. Windows 输出的 Visual 为 Minimized 时可读取控件树；执行菜单或截图前，按当前接管委托用 `& $ui Show -Handle $h` 恢复对应窗口，并重读状态。若还需占用前台鼠标且用户只委托后台工作，说明需要的动作后再切换。指针动作要求目标在前台且目标点无遮挡，绘图脚本不会抢焦点。几何或目标像素变化时，重新截图再定位。黑屏、遮挡或显示对象不清时，先恢复相应视图并检查，确认后继续。
4. Windows 本机实测过 SMI 的窗口识别、菜单展开/收起和窗口级 PNG。各实验的拾取、拖动、任务计算及成果导出需在实际教学工区逐项复核。已有课程成果优先从 SMI 导出，见 §3.19 pp.50–51；需留图时保留原图比例、刻度、线号及图例。

若当前环境已有可用的 orca-computer-use，也可按其版本匹配指南操作；先读窗口状态，再做动作并验证。本机初次验收时 Orca 的 Windows 提供程序被安全软件拦截，验证通过的菜单与截图走上述 Windows 原生路径。
