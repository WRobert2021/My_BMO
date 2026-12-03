"""Offscreen attachment UI probe with invented content and no runtime service."""

import json
from pathlib import Path
import sys
import tempfile
import threading

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QEventLoop, QMetaObject, QObject, QPointF, QThread, QTimer, QUrl, Slot
from PySide6.QtGui import QColor, QGuiApplication, QImage
from PySide6.QtQuick import QQuickView


class Controller(QObject):
    def __init__(self):
        super().__init__()
        self.requests = []

    @Slot(str, str)
    def requestViewAction(self, action, value):
        self.requests.append((action, value))


def pump():
    loop = QEventLoop()
    QTimer.singleShot(80, loop.quit)
    loop.exec()


app = QGuiApplication([])
from bmo.qt.views.imessage_relay import QtIMessageRelayView

class ProbeHost:
    updated_on_gui = False
    def present(self, view):
        pass
    def update(self, view):
        self.updated_on_gui = QThread.currentThread() is app.thread()
    def dismiss(self, view):
        pass

host = ProbeHost()
adapter = QtIMessageRelayView(host, status_provider=lambda: None,
    reconcile_recent=lambda callback: False, reconcile_month=lambda *args: False,
    on_close=lambda: None)
worker = threading.Thread(target=adapter.refresh)
worker.start()
worker.join(2)
pump()
assert not worker.is_alive() and host.updated_on_gui
adapter.close()
controller = Controller()
window = QQuickView()
window.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
with tempfile.TemporaryDirectory(prefix="bmo-attachment-qml-") as directory:
    image_path = Path(directory) / "Invented photo.png"
    image = QImage(160, 100, QImage.Format.Format_RGB32)
    image.fill(QColor("#5bc9c2"))
    assert image.save(str(image_path))
    attachment = {"label": image_path.name, "media_category": "photo", "source": QUrl.fromLocalFile(str(image_path))}
    draft = {"mode": "reply", "recipient": "+15555550100", "draftId": "invented-draft",
             "messageId": "invented-message", "replyPreview": "Invented original message"}
    model = {"messages": [], "composer": draft, "outboundConfirmation": None,
        "outboundAvailable": True, "attachmentsAvailable": True, "mediaPreparing": False,
        "draftAttachments": [attachment], "voiceState": "idle", "voiceDurationSeconds": 0,
        "voiceAvailable": True, "voiceMessage": "",
        "selectedAttachment": None, "error": "", "outboundMessage": "", "healthy": True}
    window.setInitialProperties({"controller": controller, "viewModel": model})
    window.setSource(QUrl.fromLocalFile(str(Path("bmo/qt/qml/IMessageRelayView.qml").resolve())))
    assert window.status() == QQuickView.Status.Ready, window.errors()
    window.resize(800, 420)
    window.show()
    pump()
    root = window.rootObject()
    assert root.width() == 800 and root.height() == 420
    def find(name):
        value = root.findChild(QObject, name)
        assert value is not None, name
        return value
    def snapshot(suffix):
        if len(sys.argv) > 1:
            assert window.grabWindow().save(sys.argv[1] + "-" + suffix + ".png")
    review = find("relayReviewMessageButton")
    recorder = find("relayRecordVoiceButton")
    picker = find("relayAttachButton")
    assert find("relayRecipientField").property("readOnly")
    assert review.property("enabled") and not recorder.property("enabled")
    bottom = review.mapToScene(QPointF(0, review.property("height"))).y()
    assert 350 <= bottom <= 420, bottom
    snapshot("photo")
    model = dict(model, draftAttachments=[], voiceAvailable=False,
                 voiceMessage="Voice recording is unavailable.")
    root.setProperty("viewModel", model)
    pump()
    assert not recorder.property("enabled") and picker.property("enabled")
    model = dict(model, voiceAvailable=True, voiceState="starting", voiceMessage="Preparing microphone…")
    root.setProperty("viewModel", model)
    pump()
    assert recorder.property("text") == "STOP RECORDING"
    assert recorder.property("enabled") and not review.property("enabled")
    assert QMetaObject.invokeMethod(recorder, "clicked")
    assert controller.requests[-1] == ("relay_stop_voice", "")
    model = dict(model, voiceState="stopping", voiceMessage="Finishing recording…")
    root.setProperty("viewModel", model)
    pump()
    assert not recorder.property("enabled") and not review.property("enabled")
    model = dict(model, draftAttachments=[], voiceState="recording", voiceDurationSeconds=12)
    root.setProperty("viewModel", model)
    pump()
    assert recorder.property("text") == "STOP RECORDING"
    assert not review.property("enabled")
    assert QMetaObject.invokeMethod(recorder, "clicked")
    assert controller.requests[-1] == ("relay_stop_voice", "")
    voice = {"label": "Voice message", "media_category": "audio", "source": QUrl.fromLocalFile(str(Path(directory) / "invented.wav"))}
    model = dict(model, voiceState="ready", draftAttachments=[voice])
    root.setProperty("viewModel", model)
    pump()
    assert recorder.property("text") == "RE-RECORD"
    assert recorder.property("enabled") and not picker.property("enabled")
    assert review.property("enabled")
    snapshot("voice")
    confirmation = {"kind": "media", "confirmation_id": "invented-confirmation", "is_reply": True,
        "recipient_ids": ["+15555550100"], "media_names": ["Invented %s.png" % index for index in range(10)],
        "text": "Invented caption " * 100}
    model = dict(model, composer=None, outboundConfirmation=confirmation, voiceState="idle",
        draftAttachments=[dict(attachment, label="Invented %s.png" % index) for index in range(10)],
        replyPreview="Invented original message")
    root.setProperty("viewModel", model)
    pump()
    send = find("relayConfirmSendButton")
    assert find("relayConfirmationText").property("readOnly")
    assert find("relayConfirmationAttachments").property("count") == 10
    assert send.mapToScene(QPointF(0, send.property("height"))).y() <= 420
    assert QMetaObject.invokeMethod(send, "clicked")
    assert controller.requests[-1] == ("relay_confirm_outbound", "invented-confirmation")
    snapshot("confirmation")
    window.close()
print(json.dumps({"checks": "attachment controls, recording states, confirmation, geometry"}))
