# 多平台发布助手（Flutter 版）

桌面版，Windows / macOS。扫描本地成品文件夹，编辑各平台文案，检查封面与字数，打开上传页并复制文案。不点击发布。

数据格式与 Python 版相同：`publish.json` / `metadata.md`（旧名 `发布素材.md` 仍可读）、平台覆盖写回 `platforms.<id>`、发布链接存 `links.json`。格式说明见仓库根目录 README。

## 运行

需要 Flutter SDK（stable）。桌面版读写本机文件夹；Web 版不能访问本机文件夹。首次打开选择根目录（会记住）。

```bash
flutter pub get
flutter run -d windows      # 或 macos / chrome
flutter build windows --release
flutter build macos --release
flutter build web --release
```

GitHub Actions（`.github/workflows/build.yml`）构建 Windows 与 macOS 产物。

macOS 未签名应用首次打开：右键 → 打开。Windows SmartScreen：更多信息 → 仍要运行。

## 限制

- 不做浏览器自动化。填写流程为打开上传页、粘贴复制的文案；自动填写用 Python 版。
- 「登录状态」打开已选平台的上传页，在页面里登录；不检测登录态。

## 代码

- `lib/src/models.dart`：平台注册表（字段、步骤）
- `lib/src/logic.dart`：元数据解析、覆盖合并、步骤推导
- `lib/src/home.dart` / `detail.dart` / `sheets.dart`：界面
- `lib/src/glass.dart`、`shaders/liquid_glass.frag`：玻璃材质
- `lib/src/fs_*.dart`：桌面 / Web 文件访问
- `test/`：逻辑与文件往返测试

平台图标来自 [Simple Icons](https://simpleicons.org)（CC0）；西瓜视频图标来自字节跳动 [IconPark](https://iconpark.oceanengine.com/)，采用 Apache License 2.0，颜色改为 #FE0944，见 `../NOTICE`。商标归各权利人所有。Logo 在 `assets/logo.svg`。
