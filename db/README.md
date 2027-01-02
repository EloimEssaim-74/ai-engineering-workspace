# 账本迁移 001

在 P04 根目录使用 Python 3.11+ 标准库、Docker Desktop 的 desktop-linux 上下文和本地 postgres:16-bookworm 镜像。启动器不下载镜像。仅使用合成数据。测试不依赖开发库。

~~~powershell
python -X utf8 infra/pg.py static
$run = New-Item -ItemType Directory "results/m02-$(Get-Date -Format yyyyMMddHHmmss)"
python -X utf8 -u infra/pg.py test *> "$run/test.log"
$LASTEXITCODE
~~~

test 启动两个顺序独立的 p04_test 实例，各用随机容器名、临时文件系统、随机口令，无宿主端口。每次检查空库、升级、系统目录、回退、再次升级、正常写入与 SQLSTATE、回滚后空表。比较两轮结构，最后一行应为 PASS independent rebuilds 且退出 0。仅停止本次新建的测试容器，退出时自动回收。固定夹具，无随机业务种子。超长备注由 varchar(200) 在 CHECK 前拒绝，预期 22001。

开发容器 p04-ledger-dev 绑定 127.0.0.1:55404，数据库 p04_dev，初始化角色 p04。开发口令通过当前进程环境提供，不进仓库。开发容器保留自身数据，测试不挂载该卷。

~~~powershell
$env:P04_PASSWORD = Read-Host -MaskInput 'P04 local password'
python infra/pg.py init
python infra/pg.py up
python infra/pg.py down
python infra/pg.py up
python infra/pg.py rebuild
python infra/pg.py stop
python infra/pg.py start
~~~

init 只执行一次，恢复用 start。版本 001 仅支持空库到两表的单步迁移，按编号成对维护 up/down，重复升级会报错。回退锁表后检查库名与空表，有数据则中止。rebuild 分两次事务执行 down 和 up，若后者失败，修复后从 up 恢复。禁止对个人账本执行。四个基础索引由主键和唯一约束生成，列表索引留到 M06。

## M02-R 桌面复验

在普通 PowerShell 7 的项目根执行。需 Python 3.11+，可加 -Python 指定解释器完整路径。

~~~powershell
docker --context desktop-linux version
docker --context desktop-linux image inspect postgres:16-bookworm --format "{{.Id}}"
pwsh -NoProfile -File ./infra/retest.ps1
$LASTEXITCODE
~~~

先确认有 Server 输出。若桌面也无法连接，检查 Docker Desktop 的 Linux Engine 是否就绪。仅当已连通且提示 No such image 时再准备对应镜像。脚本不会自动拉取。

无 Docker 时可将本机 PostgreSQL 16 的 bin 目录放在当前终端 PATH 首位，执行以下命令。

~~~powershell
pwsh -NoProfile -File ./infra/retest.ps1 -Mode native
$LASTEXITCODE
~~~

原生入口使用 initdb、pg_ctl、postgres、psql，忽略继承的 PG 连接变量，仅使用两轮新建的临时集群、回环动态端口、随机 SCRAM 口令和 p04_test。两种方式共用 check_cluster 和迁移 SQL。每轮命令记录在 results/m02-r-时间戳/commands.log，环境见 env.log，原始输出见 static.log 与 test.log 或 native.log。仅当两步均退出 0、实库日志最后一行为 PASS independent rebuilds 且脚本退出 0，才提交 CTRL 复核。

### Python 与镜像预检

pwsh -NoProfile -File ./infra/retest.ps1 -PullIfMissing 会依次探测项目虚拟环境、PATH 和当前用户 uv 管理的 Python，跳过 WindowsApps 占位程序，要求 3.11+。显式 -Python 优先且不回退。静态校验通过后检查服务端，仅当明确返回 No such image 且指定该开关时拉取 postgres:16-bookworm。默认不下载。预检失败见 env.log、image.log 或 pull.log。

## 2027-01-02 · M03 回归

M02 f0cc64b 已由 CTRL 验收合并。M03 实测提交 4bbf389 的 verify_m03.ps1 使用同一迁移和 check_cluster，在独立 PostgreSQL 16.16 空库完成 up/down/up、列及索引核对、24 个预期拒绝、双表快照及回滚空表，退出 0。详见 results/m03-20270102203507115/postgres.log。此次单轮迁移回归补充历史 M02 双轮独立重建证据，未修改迁移。
