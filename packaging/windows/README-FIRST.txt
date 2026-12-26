VoxFit 0.1.1 - Quick start (English)                      中文说明在下方
======================================================================

VoxFit checks a dry vocal recording on your own computer before you mix
it. It never uploads your audio. You do not need GitHub, Python or the
command line.

1. UNZIP
   Right-click the downloaded ZIP file and choose "Extract All...".
   Open the extracted "voxfit" folder. Do not run anything from inside
   the ZIP, and keep every file and the "_internal" folder together.

2. DOUBLE-CLICK AND PICK A FILE, OR DRAG A FILE ONTO THE LAUNCHER
   Double-click "Drag WAV here.bat" and choose your recording (.wav, also
   .flac or .mp3) in the window that opens. Or drag the recording with the
   mouse and drop it onto "Drag WAV here.bat". Either way you can choose
   several files at once. A black window shows the progress and stays
   open until you press Enter. voxfit.exe works the same way.

3. READ THE REPORT
   The report opens in your web browser. It is saved next to your audio
   with the full file name in front, for example
   "take.wav (VoxFit report).html". Checking the same file again replaces
   its old report; reports of other files are never overwritten.
   Double-click the report to open it again later.

"Windows protected your PC"
   Windows may show this blue window the first time. VoxFit is free and
   not code-signed (a signing certificate costs money every year), so
   Windows does not recognize it yet. Click "More info", then
   "Run anyway". Only do this for a ZIP you downloaded from
   https://github.com/Pokiey/voxfit/releases
   Windows may instead show "Open File - Security Warning" with
   "The publisher could not be verified" when you use the launcher
   (Drag WAV here.bat). Click "Run". To stop this question for the
   launcher, untick "Always ask before opening this file".
   If "Run anyway" is missing, or to avoid these warnings entirely:
   right-click the ZIP before extracting, choose Properties, tick
   "Unblock", click OK, then extract again.

Reading the report
   The headline at the top is the verdict: ready to mix, usable (fix the
   marked issues while mixing), check the marked issues, re-record, or
   unable to assess. Each card below is one kind of problem. The colored
   blocks on the gray waveform show where it happens; click a block or a
   row to replay that moment. In the plosive card, orange marks may still
   be audible (replay these first) and light blue marks may be subtle.

Accuracy limits
   VoxFit gives hints, not final judgments.
   - Plosive marks are roughly half accurate and for reference only.
   - Breaths and mouth noise (clicks, smacks) are not detected at all.
   - Sibilance (harsh "s" sounds) is reference information only; in a
     listening test it caught none of the labeled cases.
   Always listen before you re-record or process anything.

If something goes wrong
   The window always stays open with a message. The launcher, and
   voxfit.exe when you drop files on it, also write VoxFit-log.txt in the
   voxfit folder (or in your %TEMP% folder if the voxfit folder is
   read-only). If you report a problem, copy
   the relevant lines from that file, but remove your folder and file
   names first: the log contains your local file paths.

Privacy
   The HTML report contains your audio. Do not share it if the recording
   is private.

Feedback and help
   https://github.com/Pokiey/voxfit
   Report wrong detections or problems under "Issues", ask questions
   under "Discussions". You never need to upload audio.


VoxFit 0.1.1 - 快速上手（中文）
======================================================================

VoxFit 在你自己的电脑上检查干声录音，帮你在混音前发现问题。它不会上传你的
音频。你不需要 GitHub、Python，也不需要命令行。

1. 解压
   右键点击下载的 ZIP 文件，选择“全部解压缩...”。打开解压出来的 voxfit
   文件夹。不要在 ZIP 里直接运行任何文件，所有文件和 _internal 文件夹
   要放在一起。

2. 双击后选择文件，或把文件拖到启动器上
   双击 “Drag WAV here.bat”，在弹出的窗口里选择录音文件（.wav，也支持 .flac
   和 .mp3）；或者用鼠标把录音文件拖到 “Drag WAV here.bat” 上松开。两种方式
   都可以一次选择多个文件。黑色窗口会显示进度，按回车键后才会关闭。
   voxfit.exe 用法相同。

3. 看报告
   报告会自动在浏览器里打开，并保存在音频旁边，文件名为
   “完整文件名 (VoxFit report).html”，例如 “take.wav (VoxFit report).html”。
   再次检查同一个文件会替换它的旧报告，不会覆盖其他文件的报告。
   以后双击报告文件就能再次打开。

出现“Windows 已保护你的电脑”怎么办
   第一次运行时 Windows 可能弹出蓝色窗口。VoxFit 是免费软件，没有购买代码
   签名证书（证书每年都要付费），所以 Windows 暂时不认识它。点击“更多信息”，
   再点击“仍要运行”。只对从 https://github.com/Pokiey/voxfit/releases
   下载的 ZIP 这样做。
   Windows 也可能弹出“打开文件 - 安全警告”，提示“无法验证发布者”。点击
   “运行”即可。这个提示只针对启动器（Drag WAV here.bat）；取消勾选
   “打开此文件前总是询问”后，启动器就不会再问。
   如果没有“仍要运行”按钮，或想彻底避免这些提示：解压前先右键点击 ZIP 文件，
   选择“属性”，勾选“解除锁定”，点击“确定”，然后重新解压。

怎么看报告
   最上面的大标题是结论：可以直接用、可以用（混音时处理标出的问题）、先确认
   标出的问题、建议重录，或无法判断。下面每张卡片是一类问题。灰色波形上的
   彩色块表示问题出现的位置，点击色块或列表即可试听那一段。喷麦卡片中，橙色
   标记可能仍听得到（优先复听），浅蓝色标记可能不明显。

准确度说明
   VoxFit 只给出提示，不是最终判断。
   - 喷麦标记约一半准确，仅供参考。
   - 完全不检测呼吸声和口水音（咂嘴、口腔杂音）。
   - 齿音只作参考信息；在试听测试中，标注的齿音一处也没有检出。
   重录或处理之前，请一定先自己试听。

出现问题时
   窗口总会停留并显示提示。启动器，以及把文件拖到 voxfit.exe 上时，都会在
   voxfit 文件夹里写入 VoxFit-log.txt（该文件夹无法写入时改写到 %TEMP% 文件夹）。
   反馈问题时可以复制其中相关的几行，但请先删掉文件夹名和文件名：日志里有
   你电脑上的文件路径。

隐私
   HTML 报告里包含你的音频。录音不想公开时，请不要分享报告。

反馈与帮助
   https://github.com/Pokiey/voxfit
   检测不准或遇到问题请到 “Issues” 反馈，提问请到 “Discussions”。
   反馈时不需要上传音频。

Advanced users: run "voxfit.exe check --help" in a terminal, and see README.md.
高级用户：在终端运行 “voxfit.exe check --help”，并参阅 README.md。
