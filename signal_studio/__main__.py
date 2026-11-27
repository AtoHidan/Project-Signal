import os
from pathlib import Path
import sys


def main():
    from .playback_controls import configure_backend
    configure_backend()
    if len(sys.argv)>1 and sys.argv[1]=='--capture-test':
        import json,time
        from .store import Store
        from .capture import Capture
        from .media import probe
        store=Store(sys.argv[2])
        store.save_settings({'capture_audio':True,'capture_microphone':False,'capture_height':720,'capture_fps':30,'auto_record':False,'auto_process_capture':False})
        capture=Capture(store)
        try:
            capture.handle('record');time.sleep(3);capture.handle('bookmark');capture.handle('record')
            row=store.rows('SELECT * FROM recordings ORDER BY id DESC LIMIT 1')[0]
            report={'capture':probe(row['path']),'markers':json.loads(row['manual']),'source':'controlled private desktop test'}
            (store.root/'capture-test.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
        except Exception:
            import traceback
            (store.root/'capture-error.txt').write_text(traceback.format_exc(),encoding='utf-8');sys.exit(1)
        finally:capture.end_process()
        return
    if len(sys.argv)>1 and sys.argv[1]=="--ocr":
        from .ocr import main as ocr
        try: ocr(sys.argv[2])
        except Exception: sys.exit(1)
        return
    if len(sys.argv) > 1 and sys.argv[1] == "--transcribe":
        from .transcribe import main as transcribe
        try:
            transcribe(sys.argv[2:])
        except Exception:
            import traceback
            # Windowed portable builds have no stderr. Persist errors without a crash dialog.
            if len(sys.argv) > 4:
                Path(sys.argv[4] + ".error.txt").write_text(traceback.format_exc(), encoding="utf-8")
            sys.exit(1)
        return
    if len(sys.argv)>1 and sys.argv[1]=="--produce-test":
        import json
        from .store import Store
        from .media import ingest
        from .engine import Service
        store=Store(sys.argv[3])
        try:
            rid,_=ingest(store,sys.argv[2],stable_seconds=0)
            if "--use-settings" not in sys.argv[4:]:
                store.execute("UPDATE recordings SET manual=? WHERE id=?",(json.dumps([{"time":5,"label":"Portable validation"}]),rid))
            options=store.settings()
            if "--use-settings" not in sys.argv[4:]:
                options.update(target_count=1,clip_seconds=6,resolution="720 × 1280")
            job_id=store.enqueue(rid,options)
            claimed=store.claim()
            if claimed: Service(store).produce(claimed)
            (store.root/"portable-production.json").write_text(json.dumps(store.rows("SELECT path FROM clips WHERE job_id=?",(job_id,))),encoding="utf-8")
        except Exception:
            import traceback
            (store.root/"portable-error.txt").write_text(traceback.format_exc(),encoding="utf-8")
            sys.exit(1)
        return
    smoke = len(sys.argv)>1 and sys.argv[1]=="--smoke-test"
    if smoke:
        os.environ["QT_QPA_PLATFORM"]="offscreen"
    from PySide6.QtCore import QLockFile
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication, QMessageBox
    from .store import Store
    from .studio_ui import STYLE, StudioWindow as Window
    app = QApplication(sys.argv)
    app.setApplicationName("SIGNAL")
    app.setOrganizationName("SIGNAL Local")
    app.setStyle("Fusion")
    from .brand import install
    install(app)
    app.setStyleSheet(STYLE)
    store = Store()
    lock = QLockFile(str(store.root / "studio.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(50):
        QMessageBox.information(None, "SIGNAL is already running", "Another SIGNAL instance is using this library. Close it before opening another.")
        return
    window = Window(store,start_service=not smoke)
    if '--background' not in sys.argv:window.show()
    if smoke:
        from PySide6.QtCore import QTimer
        from PySide6.QtGui import QFontDatabase
        import json
        import psutil
        output=Path(sys.argv[2])
        output.mkdir(parents=True,exist_ok=True)
        for font in ("segoeui.ttf","segoeuib.ttf","consola.ttf","seguisym.ttf"):
            QFontDatabase.addApplicationFont("C:/Windows/Fonts/"+font)
        def capture():
            try:
                for index in range(7):
                    window.navigate(index)
                    app.processEvents()
                window.navigate(0)
                app.processEvents()
                window.grab().save(str(output/"portable-ui.png"))
                report={"pages":7,"rss_mb":round(psutil.Process().memory_info().rss/1024**2,1)}
                media=os.environ.get('SIGNAL_SMOKE_MEDIA','')
                if media and Path(media).is_file():
                    from .player import SourcePlayer
                    preview=SourcePlayer({'name':Path(media).stem,'path':media,'id':None},store,window)
                    window.smoke_player=preview
                    frames={'count':0}
                    def decoded(frame):
                        if frame.isValid():
                            frames['count']+=1
                            if frames['count']==1:
                                image=frame.toImage()
                                if not image.isNull():image.save(str(output/'portable-decoded-frame.png'))
                    preview.player.videoOutput().videoSink().videoFrameChanged.connect(decoded)
                    preview.show();preview.player.play()
                    def finish():
                        report.update(player_position_ms=preview.player.position(),waveform_samples=len(preview.waveform.samples),player_error=preview.player.errorString(),decoded_video_frames=frames['count'])
                        preview.grab().save(str(output/'portable-player.png'))
                        (output/'portable-ui.json').write_text(json.dumps(report),encoding='utf-8')
                        preview.close();window.close()
                    QTimer.singleShot(2300,finish)
                    return
                (output/'portable-ui.json').write_text(json.dumps(report),encoding='utf-8')
                window.close()
            except Exception:
                import traceback
                (output/'portable-smoke-error.txt').write_text(traceback.format_exc(),encoding='utf-8')
                window.close()
        QTimer.singleShot(800,capture)
    code = app.exec()
    lock.unlock()
    sys.exit(code)


if __name__ == "__main__":
    main()
