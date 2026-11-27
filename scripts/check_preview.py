import json
import argparse
import os
from pathlib import Path
import sys

os.environ["QT_QPA_PLATFORM"]="offscreen"
from PySide6.QtCore import QTimer,QUrl
from PySide6.QtWidgets import QApplication
from PySide6.QtMultimedia import QAudioOutput,QMediaPlayer,QVideoSink


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("source",type=Path)
    parser.add_argument("--output",type=Path,default=Path("validation"))
    parser.add_argument("--seconds",type=float,default=3.5)
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    app=QApplication([])
    player=QMediaPlayer()
    audio=QAudioOutput()
    audio.setMuted(True)
    player.setAudioOutput(audio)
    sink=QVideoSink()
    player.setVideoSink(sink)
    report={"decoded_frames":0,"error":"","max_position_ms":0}
    def frame(value):
        if value.isValid():
            report["decoded_frames"]+=1
            if report["decoded_frames"]==10:
                value.toImage().save(str(args.output/"qt-preview-frame.png"))
    sink.videoFrameChanged.connect(frame)
    player.positionChanged.connect(lambda p:report.update(max_position_ms=max(report["max_position_ms"],p)))
    player.errorOccurred.connect(lambda *args:report.update(error=player.errorString()))
    player.setSource(QUrl.fromLocalFile(str(args.source.resolve())))
    player.play()
    def done():
        player.stop()
        (args.output/"preview-report.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
        app.quit()
    QTimer.singleShot(int(args.seconds*1000),done)
    app.exec()
    assert report["decoded_frames"]>10 and report["max_position_ms"]>1000 and not report["error"],report
    print(report)


if __name__=="__main__":
    main()
