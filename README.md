# 冲牙大作战 · Tooth Splash

**V1.0.1**　·　单人街机射击　·　USB 光枪 / 鼠标　·　Python 3.10+ 与 pygame-ce

牙缝里的黄菌刚探出头，绿墨菌就把视野糊住了。先冲开墨汁，还是趁目标重叠时打出连击？拿起水枪，你只有 60 秒。

[下载 V1.0.1 游戏包](https://github.com/QiYi92/ToothSplash/releases/download/V1.0.1/tooth-splash-1.0.1.alita)　·　[获取阿利塔街机盒子](https://github.com/QiYi92/ALITA-GameBox/releases/tag/V1.3)　·　[观看玩法演示](media/tooth-splash.webm)

![冲牙大作战首页](docs/home.png)

## 两种玩法

| 计分模式 | 闯关模式 |
| --- | --- |
| ![白框模式下的喷水准星](docs/optical.png) | ![第三关绿墨菌](docs/action3.png) |
| 在 60 秒内冲掉尽可能多的细菌和污垢。目标重叠时，同一股水流能同时命中多个目标。 | 每关限时 60 秒。迎战巨拳菌王、疾风飞菌和三只绿墨菌，连续打通三关后按总用时排名。 |

黄菌缩回牙缝时先换目标。污垢会保留已冲洗的进度，绿墨菌喷出的墨汁也能用水冲开。计分和通关用时各保留本机前十名。

## 在 ALITA 上玩

1. 下载上方的 `.alita` 文件，原样放进 **ALITA-GameBox/game/**。如果安装了包含本作的 V1.3 整合包，可以直接开始。
2. 接上光枪，确认大厅顶部显示已连接。首次使用可在右上角「系统设置 → 光枪校准」完成九点校准。
3. 用鼠标选择计分或闯关。保持枪身水平，先对准屏幕中心，确保镜头能看到白框四边。绿色准星出现后有 2 秒准备时间，随后自动喷水。移出画面或丢失定位即停止喷水。
4. 右键或右上角按钮暂停，选择「结束游戏」返回大厅。玩法指南右边的齿轮可以切换输入、选择分辨率和显示摄像头预览。

![准备时准星跟随光枪，倒计时期间不喷水](docs/prepare.png)

## 在电脑上玩

解压本版本的源码，进入含有 `main.py` 的目录。电脑需要 Python 3.10 或更高版本以及中文字体。

```sh
python -m pip install -r requirements.txt
python main.py
```

移动鼠标瞄准，按住左键或空格喷水。Esc 暂停，F11 切换全屏，M 静音，F3 显示帧率。光枪功能由 [ALITA V1.3](https://github.com/QiYi92/ALITA-GameBox) 提供，独立运行默认使用鼠标。

## 开发与打包

在本仓库根目录执行下列命令。示例假定两个仓库位于同一父目录。打包只读取 `game.json` 的 `files` 白名单。请勿将普通 GitHub 源码压缩包改名后直接投放到盒子。

```sh
python test_game.py
python ../ALITA-GameBox/alita_package.py pack . ../ALITA-GameBox/game/tooth-splash-1.0.1.alita
python ../ALITA-GameBox/alita_package.py check ../ALITA-GameBox/game/tooth-splash-1.0.1.alita
```

光枪集成测试需要把环境变量 `ALITA_ROOT` 指向平台源码根目录，再运行 `python test_lightgun.py`。原生定位用例需先在 Linux 编译平台的 `lightgun/librim.so`。开发工具 `bake_tongue.py` 另需 NumPy，正常游玩可直接使用现成素材。

本机排行榜沿用 `ToothSplash/records.db`，位于 Windows 的本地应用数据目录或 Linux 的 XDG 数据目录。摄像头取景和校准偏移不会写入游戏包。更多接入细节见[游戏开发规范](https://github.com/QiYi92/ALITA-GameBox/blob/V1.3/docs/game-development.md)。
