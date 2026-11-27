"""Executed decisions, clickable timeline points and persistent creative feedback."""
import json,html
from pathlib import Path
from PySide6.QtCore import Qt,QUrl
from PySide6.QtWidgets import QDialog,QVBoxLayout,QHBoxLayout,QTextBrowser,QPlainTextEdit,QSplitter
from .ui import label,button,duration
from .playback import MediaViewer


class SummaryDialog(QDialog):
    def __init__(self,clip,store,parent=None):
        super().__init__(parent);self.clip=clip;self.store=store;self.setWindowTitle("SIGNAL · Editor's summary");self.resize(1280,850)
        root=QVBoxLayout(self);root.addWidget(label("What actually changed",'heading'));split=QSplitter();root.addWidget(split,1)
        self.viewer=MediaViewer(store,self);split.addWidget(self.viewer);right=QTextBrowser();right.setOpenLinks(False);split.addWidget(right);split.setSizes([760,480])
        folder=Path(clip['path']).parent;path=folder/'editor-summary.json'
        self.summary=json.loads(path.read_text(encoding='utf-8')) if path.is_file() else None
        manifest=folder/'manifest.json';self.manifest=json.loads(manifest.read_text(encoding='utf-8')) if manifest.exists() else {}
        if self.summary:
            s=self.summary;ops=s['operations'];parts=[f"<h2>{html.escape(s['production_type'])} · {html.escape(s['creative_mode'])}</h2>",f"<p>{duration(s['original_seconds'])} original → {duration(s['final_seconds'])} final<br>{s['source_seconds_removed']:.1f} source seconds removed</p>",'<ul>']
            parts += [f'<li>{html.escape(k.replace("_"," ").capitalize())}: {v}</li>' for k,v in ops.items()]
            parts += ['</ul>',f"<p>Captions: {s['caption_percent']}% · Audio: {html.escape(s['audio_treatment'])}</p>",f"<p>{html.escape(s['creative_reason'])}</p>"]
            for d in s['decisions']:
                parts.append(f"<p><a href='output:{d['output_start']}'>{duration(d['output_start'])} output</a> · <a href='source:{d['source_start']}'>{duration(d['source_start'])} source</a><br>Model rationale · review required:<br>{html.escape(d['reason'])}</p>")
            parts.append('<p>'+html.escape('; '.join(s['analysis_limitations']) or 'No analysis fallback recorded. Subjective quality still needs your review.')+'</p>');right.setHtml(''.join(parts))
            self.viewer.load(clip['path'],[{'time':d['output_start']} for d in s['decisions']])
        else:right.setPlainText('This earlier export has no verified editor summary. Open its saved editing plan and production details; SIGNAL will not invent an execution history.');self.viewer.load(clip['path'])
        right.anchorClicked.connect(self.seek)
        self.feedback=QPlainTextEdit();self.feedback.setMaximumHeight(65);self.feedback.setPlaceholderText('Optional feedback on the whole edit or a timestamp: what worked, what should change?');root.addWidget(self.feedback)
        actions=QHBoxLayout();actions.addWidget(button('Save feedback for future edits',self.save_feedback));actions.addStretch();actions.addWidget(button('Close',self.accept));root.addLayout(actions);self.notice=label('','muted',True);root.addWidget(self.notice)
    def seek(self,url):
        kind,value=url.toString().split(':',1)
        if kind=='source':
            source=self.manifest.get('source');self.viewer.load(source) if source else None
        elif self.viewer.path!=Path(self.clip['path']):self.viewer.load(self.clip['path'])
        self.viewer.player.setPosition(int(float(value)*1000))
    def save_feedback(self):
        text=self.feedback.toPlainText().strip()
        if not text:return
        self.store.execute('UPDATE clips SET feedback=? WHERE id=?',(text,self.clip['id']))
        from .learning import add,review
        identity=add(self.store,'https://signal.invalid/production-feedback',self.clip.get('creative_mode','Shitpost'),text);review(self.store,identity,'approved',text)
        self.notice.setText('Feedback saved. Relevant reviewed preferences will guide future productions.')
    def done(self,result):self.viewer.stop();super().done(result)
