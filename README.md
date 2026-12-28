# SMI 操作大师

面向 Windows 版 Pegete SMI 4.5 的中文 Codex 技能。可以直接用中文安排地震解释任务，也可以在 PowerShell 中单独运行层位和断层脚本。

[下载技能包](https://github.com/CGD040507/smi-operator/raw/refs/heads/main/smi-operator.zip) · [查看技能入口](SKILL.md) · [本机操控说明](references/desktop.md)

| 想完成的工作 | 从这里开始 | 重点查看 |
| --- | --- | --- |
| 联络线已完成，继续加密主测线 | [4×4 层位追踪](references/horizon-tracking.md) | 黑色波峰、锁定点、主联络线交点 |
| 底图出现突变、条带或孤岛 | [跳点检查与修复](references/horizon-tracking.md) | 同色标前后图、穿点剖面、逐点改变量 |
| 结合两个目的层补充断层 | [8×8 断层解释](references/fault-tracking.md) | 沿层增强图、断层棒、逐层交切与候选段 |

## 安装与检查

1. [下载 smi-operator.zip](https://github.com/CGD040507/smi-operator/raw/refs/heads/main/smi-operator.zip)，解压后将其中的 `smi-operator` 文件夹放入 `%USERPROFILE%\.codex\skills\`。升级前先备份自定义配置，避免解压成两层同名文件夹。
2. 安装 Python 3.11 或更高版本。在 PowerShell 中执行下方命令。第一条检查应返回 `True`，最后两条应显示参数帮助。
3. 在能操作 Windows 桌面的 Codex 会话中调用 `$smi-operator`。操作软件时需安装 SMI、具备相应模块权限并打开目标工区。仅运行合成测试无需启动 SMI。

```powershell
Test-Path "$HOME\.codex\skills\smi-operator\SKILL.md"
Set-Location "$HOME\.codex\skills\smi-operator"
python --version
python -m pip install numpy scipy Pillow
python -B scripts/horizon_track.py --help
python -B scripts/fault_track.py --help
```

**第一次调用建议只读核对。** 以下示例中的 C3、D72、F03 和 F04 是示范名称，使用时替换为当前工区对象。

> 使用 `$smi-operator` 检查当前 SMI 工区，列出地震体、相干体、已有层位和断层组。核对 L、T 线号范围、网格起线、时间采样间隔，以及黑色波峰对应的振幅极性。只检查，不写入。

## 层位追踪与跳点修复

**4×4 指主测线 L 和联络线 T 各隔 4 条线选一条，选中剖面上仍逐道追踪。** 已有联络线时，先核准交点和井旁标定，再锁定可信拾取。

1. **定相位。** 对照井旁标定与相邻剖面，确认目标黑峰属于同一反射周期。黑色对应原始正峰时设 `black_sign=1`，对应负峰时设为 `-1`。
2. **加密。** 按实际起线设置 `grid_start_LT` 和 `step_LT=[4,4]`。用 `locked` 保护井控与可信联络线，用 `blocks` 限制跨断层追踪。
3. **查跳点。** 在同色标底图找突变，回到穿点的 L、T 剖面和邻线检查。确认串层后重新搜峰，保留真实断距。弱反射或缺少支持的位置列入复核清单。
4. **验闭合。** 有独立拾取时提供 `L_picks` 和 `T_picks`，逐交点比较时间。只有合并面时，程序排除中心道后分别从两向邻道预测，该差值不能证明独立拾取已闭合。

### 直接调用示例

**从已完成的联络线继续加密**

> 使用 `$smi-operator`，D72 联络线已经完成。先核对起线和黑峰极性，锁定已验收的联络线及井控，按 4×4 网格补齐主测线。遇到断层分盘追踪。把结果保存为独立副本，列出缺点和交点超限位置。

**检查并修复底图跳点**

> 使用 `$smi-operator` 检查 D72 全图，重点看颜色突变、孤岛和条带。对照穿点主测线、联络线及邻线，只修正确认的错层。输出同色标修复前后图、逐点修改记录和闭合检查表，单列缺少双向支持的交点。

查看 `maps.png` 和对应线号的剖面图，再用 `review.csv` 定位异常、`changes.csv` 核查改动。全部交点见 `ties.csv`，超限及缺证交点见 `ties_review.csv`。

## 双层断裂增强与断层解释

1. **平面找线索。** 沿两个目的层分别提取增强图，结合相干性和两向振幅不连续性，比较异常带的展布、偏移、分叉与终止。
2. **剖面定位置。** 在横切走向的剖面识别两盘同层错移、反射终止或拖曳。用邻线和正交剖面复核，确定控制点、倾向及顶底时间。
3. **拟合与加密。** 按实际起线配置 8×8 网格，以控制点约束断层棒。证据中断处保留分段，新增断层先标为候选。
4. **逐层验收。** 查看每条棒与各目的层的交点、接触、多交点和缺值。正交棒由拟合棒派生，交会残差只反映几何一致性。是否真正切穿仍需查原始剖面。

### 直接调用示例

**解释并补充断层**

> 使用 `$smi-operator`，结合 C3 和 D72 的沿层断裂增强图及两向原始剖面，按 8×8 网格检查已有断层的位置并补充遗漏段。新增断层先标为候选，保留旧断层组，先输出断层棒 DAT 和复核图供验收。

**专项检查 F03、F04 是否延伸至 D72**

> 使用 `$smi-operator` 复核 F03、F04。逐段列出与 C3、D72 相交或接触、未相交以及资料不足的线号。检查断层端点和分支归属，结合邻线判断是否需要延伸，不要为了穿过两个层位强行拉长断层。

查看 `map_01.png`、`map_02.png` 和指定剖面。用 `crossings.csv` 查穿层关系，`points.csv` 查坐标，`ties.csv` 查交会误差。拟合生成的 `faults.dat` 可按[SMI 导入与验收步骤](references/fault-tracking.md)导入新组，再从软件导出回读。

## PowerShell 批量运行

在技能目录执行。先把[层位配置](references/horizon-example.json)和[断层配置](references/fault-example.json)复制到工作目录并修改。以下路径为示例，两个配置分别命名为 `horizon.json` 和 `fault.json`。

- 公开包只含示例配置。自备数值型 NPY 数组，地震体和相干体按 L、T、时间排列，层位按 L、T 排列，时间单位为毫秒。输入文件路径相对 `--root`。
- **断层示例使用 4×8 合成测网。** 实际做 8×8 时，将 `step_LT` 改为 `[8,8]`，同时重设起线、坐标变换、控制线及顶底时间。不要照搬示例控制点。
- 每次指定工区外的新输出目录。脚本不会覆盖原工区。每条命令都读取指定配置，按任务选择执行。

```powershell
$data = 'D:\SurveyInput'
$job = 'D:\SurveyReview'
$h = "$job\horizon.json"
$f = "$job\fault.json"

# 层位检查与加密
python -B scripts/horizon_track.py audit --root $data --config $h --out "$job\01_check"
python -B scripts/horizon_track.py track --root $data --config $h --out "$job\02_dense"

# 审核加密结果后，将 horizon_ms.npy 复制到输入副本目录
# 在 reviewed.json 中更新 horizon 的路径、数据类型和可选哈希
python -B scripts/horizon_track.py repair --root $data --config "$job\reviewed.json" --out "$job\03_repair"

# 断层预览后，先按两向剖面调整 fault.json 中的控制点，再拟合
python -B scripts/fault_track.py --root $data --config $f --out "$job\04_preview" --preview
python -B scripts/fault_track.py --root $data --config $f --out "$job\05_fit"

# 将 SMI 实际导出的五列断层棒文件保存为 export.dat 后回读
python -B scripts/fault_track.py --root $data --config $f --out "$job\06_audit" --audit "$job\export.dat"
```

检查命令退出状态和 `summary.json`。层位 NPY 文件用于计算与复核，不能直接改名覆盖 SMI 层位文件。

## 合成数据测试

从源码仓库根目录可运行以下合成数据测试。测试在临时目录生成数据，无需启动 SMI。

```powershell
python -B tests/test_horizon.py .
python -B tests/test_fault.py .
```

测试脚本位于[源码仓库](tests)，安装 ZIP 中不含测试目录。测试覆盖错层修复、断块保护、双向时间差、断层拟合与 DAT 回读。

## 课设实验

| 章节 | 内容与操作说明 |
| --- | --- |
| 准备 | [建工区、导入数据、检查 SEG-Y 与井资料](references/course-data.md) |
| 2.1 | [井震标定与剖面拾取](references/tie-interpret.md) |
| 2.2 | [4×4 层位加密、黑色波峰追踪、跳点修复与闭合检查](references/horizon-tracking.md) |
| 2.3 | [沿层断裂增强、8×8 断层追踪、穿层检查与断层棒导入](references/fault-tracking.md) |
| 2.4–2.6 | [速度场建立、构造图分析与敏感地震属性分析](references/maps-attributes.md) |
| 2.7 | [岩石物理分析、谱模拟反演、波形指示反演与成果对比](references/inversion.md) |

## 验证范围

已在 SMI 4.5 上测试窗口识别、菜单展开与收起、窗口截图。剖面拾取、拖动标定及反演计算需要在目标工区中逐步核验。操作画布时，SMI 窗口须位于前台且目标点无遮挡。
