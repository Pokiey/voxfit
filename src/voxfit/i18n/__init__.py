import ctypes
import locale


def language():
    names = []
    try:
        names.append(locale.getlocale()[0])
    except (ValueError, OSError):
        pass
    try:
        lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()
        names.append(locale.windows_locale.get(lang_id))
    except (AttributeError, OSError):
        pass
    names = [v.lower() for v in names if v]
    return "zh" if not names or any("zh" in v or "chinese" in v for v in names) else "en"


def pair(zh, en):
    return {"zh": zh, "en": en}


VERDICTS = {
    "na": pair("无法判断，可用测量不足。", "Unable to assess. Insufficient measurements."),
    "ok": pair("可以直接用。", "Ready to mix."),
    "fix": pair("可以用，混音时处理标出的问题。", "Usable. Address the marked issues while mixing."),
    "review": pair("先确认标出的问题再用。", "Check the marked issues before mixing."),
    "retake": pair("建议重录或补录相应片段。", "Re-record the affected sections."),
}
SYMBOL = dict(na="—", ok="✓", fix="●", review="⚠", retake="✗")
EVIDENCE = dict(measurement=pair("测量值", "measurement"),
                indicator=pair("指标", "indicator"), estimate=pair("估计", "estimate"))
CONFIDENCE = dict(low=pair("低", "low"), medium=pair("中", "medium"), high=pair("高", "high"))
ROOM = dict(dry=pair("偏干", "dry"), medium=pair("中等", "moderate"), wet=pair("偏湿", "wet"))
REASONS = dict(no_pause=pair("没有停顿", "no pauses"),
               zero_pause=pair("停顿内只有数字零", "only digital silence in usable pauses"),
               short_pause=pair("可用停顿不足 1 秒", "less than 1 s of usable pauses"),
               masked=pair("尾音可能被噪声掩盖", "noise may mask the tails"),
               few_tails=pair("可用尾音少于 3 个", "fewer than three usable tails"))
ADVICE = {
    "touch": pair("峰值触顶，降低录音或导出电平即可。",
                  "Peaks reached full scale. Lower the recording or export level."),
    "plosive": pair("对未伴随削波的喷麦，可试整轨 80–100 Hz 高通。此前 100 Hz 试听中多数可接受，约三分之一仍明显。请优先复听列表前几处。",
                    "For plosives without clipping, try an 80–100 Hz high-pass on the track. Most were tolerable in a 100 Hz listening test, but about a third remained obvious. Recheck the first entries first."),
    "gain": pair("整体调小，下次把输入调小。", "Turn down the whole recording and lower the input gain next time."),
    "dc": pair("可用直流偏移消除工具处理。", "Use a DC offset remover."),
    "clipping": pair("如果这是混音或导出的文件，先降低导出电平重新导出再测；如果是原始录音，建议补录。",
                     "For a mix or export, lower the export level, export again and recheck. For an original recording, retake the affected passages."),
    "sibilance": pair("若听到刺耳齿音，局部轻用去齿音插件。", "If the esses sound harsh, try gentle local de-essing."),
    "denoise_none": pair("不需要降噪。", "No noise reduction needed."),
    "denoise_light": pair("建议开小档降噪，去底噪插件轻度处理即可。",
                          "Use a light setting on your noise reduction plug-in."),
    "denoise_medium": pair("建议开中档降噪，用去底噪插件处理后对比人声。",
                           "Use moderate noise reduction and compare the vocal before and after processing."),
    "denoise_strong": pair("建议开大档降噪，用去底噪插件处理后试听，注意保留人声细节。",
                           "Try strong noise reduction and listen for any loss of vocal detail."),
    "wet": pair("混响很难消除，建议换更干的环境补录。", "Reverb is hard to remove. Retake in a drier space."),
    "listen": pair("先试听确认，必要时另录带停顿的片段。", "Listen first. Record another take with pauses if needed."),
    "silent": pair("检查静音声道的录音设置。", "Check the recording setup for the silent channel."),
}
