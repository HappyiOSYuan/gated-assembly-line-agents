# 该用哪种测试

主控写任务书时，按改动类型挑 1–2 种，写进「情况清单」的「谁验」一栏。**不要求全做**：用不上就不写，项目里已有的先用已有的。

| 改动 | 用什么 |
|---|---|
| 解析、格式化、参数拼接 | 单测 + 改坏抽查（`references/mutation-check.md`） |
| 金额、日期、分页、排序、合并、拖动边界 | 单测 + **随机输入测试**（第 1 节） |
| 加了接口、路由、权限项、翻译，而同一份名单写在几个地方 | **名单一致检查**（第 2 节） |
| 调用数据库、版本库、SSH、更新源等外部程序 | **临时起一个真的**（第 3 节） |
| 安装包、更新、启动、文件路径 | **装好以后再测**（第 4 节） |
| 界面操作 | 界面测试，用假数据；写操作没准备假返回就拦下 |
| 界面外观 | 截图对比；动画和口味给用户看 |
| 修 bug | 补一条在旧写法上会失败的测试，记进对照表（第 5 节） |

## 1. 随机输入测试
不写死例子，写「任何输入都必须成立」的规则，再随机生成大量输入去试。

- **规则从哪来**：不越界、不重叠、总数不变、顺序无关、存了再读一样、和一个慢但简单的写法结果相同。不要把被测代码照抄一遍当标准。
- **输入要带刁钻的**：0、空、刚好在边界、差一点点、非整数、放不下、乱序、坏数据。只用均匀随机很难碰到边界。
- **固定种子**，失败时打印种子和输入，不然重现不了。单个文件控制在 5 秒内。
- **每条都要改坏一次**，确认测试会失败。
- 找到反例：先把它写成一条普通单测，再修。
- 不适合：只有一两种输入的逻辑、界面、说不出规则的功能。

例子：[ScreenRecording 时间线](https://github.com/HappyiOSYuan/ScreenRecording/blob/main/src/renderer/src/components/timeline/timelineMath.property.test.ts)（自己写随机数，不加依赖；查出过取整后越界最多 0.5 毫秒）、[SketchCanvas 保存](https://github.com/HappyiOSYuan/SketchCanvas/blob/main/app/test/saveSpec.prop.test.ts)（用 `fast-check`）。

## 2. 名单一致检查
同一份名单写在几个地方，漏改一处常常是「演示版正常，打包后才报错」。写一个小脚本从源码里取出各处的名单来比对，多了少了都报，挂进构建。

- 故意不一致的写进白名单，每条带一句原因。
- 脚本取到 0 条要报错：多半是代码换了写法，脚本已经失效。
- 能改成只写一处的，优先改成一处，不写脚本。

例子：[OpenSvn 接口名单](https://github.com/HappyiOSYuan/OpenSvn/blob/main/scripts/check-rpc.mjs)（页面、中间层、后台三处）、[ScreenRecording 翻译](https://github.com/HappyiOSYuan/ScreenRecording/blob/main/scripts/check-i18n.mjs)。

## 3. 临时起一个真的
假返回只能证明「它这样回时我们没问题」，证明不了它真会这样回。能在本机临时启动的，至少留一条用真的。

- 数据放临时目录，端口随机，只听 `127.0.0.1`，用完关掉自己起的进程。
- 不连线上环境，不用真实账号，不改用户的系统设置。
- 这台机器跑不了就跳过，但**要在结果里写明跳过了**，不能算通过。

例子：[OpenSvn 真的 SSH 服务](https://github.com/HappyiOSYuan/OpenSvn/blob/main/core/src/server/ssh_tests.rs)、[ScreenRecording 本地更新源](https://github.com/HappyiOSYuan/ScreenRecording/blob/main/scripts/test-updater.mjs)。

## 4. 装好以后再测
开发环境能跑，不等于装好的能跑：缺运行库、少打包文件、路径写死，都只在安装后出现。

- 测安装后的程序，不测源码目录里的。
- 装到带空格和中文的目录。
- 用装好的程序做一件真事，结果写成文件再核对，不只看「启动了」。
- 有自动更新的，走一遍旧版更新到新版，包括下载中断和校验不过。
- 编译机自带的运行库会掩盖问题，要单独核对安装目录里的文件。

例子：[SketchCanvas 的 Windows 流程](https://github.com/HappyiOSYuan/SketchCanvas/blob/main/.github/workflows/windows.yml)、[它的自检入口](https://github.com/HappyiOSYuan/SketchCanvas/blob/main/app/src/main/selfcheck.ts)。

## 5. 问题对照表
修过的问题多了以后，在项目文档里留一张表：

| 问题 | 提交 | 哪条测试守着 |
|---|---|---|
| <用户原话或现象> | <提交号> | <测试名；测不了就写「无：原因」> |

「无」的那几行就是每次要人看的清单。新问题先查这张表：以前修过又出现，说明守它的测试没用。

例子：[ScreenRecording](https://github.com/HappyiOSYuan/ScreenRecording/blob/main/docs/BUG-PROPERTIES.md)。
