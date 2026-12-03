"""Invented offscreen conversation UI, with optional review screenshots in /tmp."""

from pathlib import Path
import json
import sys

from PySide6.QtCore import QEventLoop, QMetaObject, QObject, QPoint, QPointF, Qt, QTimer, QUrl, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickView
from PySide6.QtQml import QQmlEngine, QQmlExpression
from PySide6.QtTest import QTest


class Controller(QObject):
    def __init__(self):
        super().__init__()
        self.requests = []

    @Slot(str, str)
    def requestViewAction(self, action, value):
        self.requests.append((action, value))


def pump():
    loop = QEventLoop()
    QTimer.singleShot(100, loop.quit)
    loop.exec()


app = QGuiApplication([])
controller = Controller()
window = QQuickView()
window.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
conversations = [{"conversation_id": f"invented-thread-{n}", "label": f"+1555555{n:04}",
    "preview": "Invented retained conversation preview", "timestamp": "2026-12-03T12:00:00+00:00",
    "unread_count": 3 if n == 0 else 0, "is_group": False} for n in range(30)]
model = {"conversationMode": True, "conversations": conversations, "messages": [],
    "selectedConversation": None, "historyPageKey": "inbox", "historyScrollTarget": "end",
    "conversationsOlder": True, "conversationsNewer": False, "historyOlder": True, "historyNewer": False,
    "outboundAvailable": True, "outboundConfirmation": None, "composer": None,
    "canReconcile": True, "busy": False, "healthy": True, "historyMessage": "",
    "error": "", "outboundMessage": "", "selectedAttachment": None}
window.setInitialProperties({"controller": controller, "viewModel": model})
window.setSource(QUrl.fromLocalFile(str(Path("bmo/qt/qml/IMessageRelayView.qml").resolve())))
assert window.status() == QQuickView.Status.Ready, window.errors()
window.resize(800, 480)
window.show()
pump()
root = window.rootObject()
state_label = QQmlExpression(QQmlEngine.contextForObject(root), root,
                            'root.sendState({send_state: "queued"})')
assert state_label.evaluate()[0] == "Not submitted"


def find(name):
    item = root.findChild(QObject, name)
    assert item is not None, name
    return item


def snapshot(suffix):
    if len(sys.argv) > 1:
        assert window.grabWindow().save(sys.argv[1] + "-" + suffix + ".png")


inbox = find("relayConversationList")
thread = find("relayThreadMessages")
assert inbox.property("visible") and not thread.property("visible")
assert inbox.property("count") == 30
assert not find("relayConversationBackButton").property("visible")
assert find("relayOlderHistoryButton").property("enabled")
assert not find("relayNewerHistoryButton").property("enabled")
snapshot("inbox")
point = inbox.mapToScene(QPointF(30, 30))
QTest.mouseClick(window, Qt.MouseButton.LeftButton,
                 pos=QPoint(int(point.x()), int(point.y())))
pump()
assert ("relay_open_conversation", "invented-thread-0") in controller.requests

messages = [{"entry_id": f"event:invented-message-{n}", "message_id": f"invented-message-{n}",
    "sender": "+15555550100" if n % 2 == 0 else "You", "text": f"Invented message {n} " + "retained text " * (n % 3),
    "direction": "incoming" if n % 2 == 0 else "outgoing", "can_reply": n % 2 == 0,
    "send_state": "on_phone" if n % 2 else "", "timestamp": "2026-12-03T12:00:00+00:00",
    "attachments": [], "reactions": []} for n in range(30)]
messages[-1]["send_state"] = "uncertain"
model = dict(model, messages=messages, selectedConversation=conversations[0], historyPageKey="thread-1")
root.setProperty("viewModel", model)
pump()
assert thread.property("visible") and not inbox.property("visible")
assert thread.property("count") == 30 and thread.property("atYEnd")
assert find("relayConversationBackButton").property("visible")
assert find("relayComposeConversationButton").property("visible")
for name in ("relayNewMessageButton", "relayComposeConversationButton", "relayOlderHistoryButton"):
    button = find(name)
    end = button.mapToScene(QPointF(button.property("width"), button.property("height")))
    assert end.x() <= 800 and end.y() <= 480, (name, end)
snapshot("thread")
assert QMetaObject.invokeMethod(find("relayOlderHistoryButton"), "clicked")
assert controller.requests[-1] == ("relay_history_older", "")
thread.setProperty("contentY", thread.property("originY") + 430)
pump()
previous = thread.property("contentY")
def anchor():
    expression = QQmlExpression(QQmlEngine.contextForObject(root), root, '''
        (function() {
            let i = root.visibleMessageIndex();
            let item = messageList.itemAtIndex(i);
            return JSON.stringify([displayedMessages[i].entry_id, item.y - messageList.contentY]);
        })()
    ''')
    value, undefined = expression.evaluate()
    assert not expression.hasError(), expression.error().toString()
    return json.loads(value)
old_anchor = anchor()
model = dict(model, messages=[dict(row, send_state="sent" if n == 29 else row["send_state"])
                               for n, row in enumerate(messages)])
root.setProperty("viewModel", model)
pump()
new_anchor = anchor()
assert old_anchor[0] == new_anchor[0] and abs(old_anchor[1] - new_anchor[1]) < 3, (old_anchor, new_anchor)
model = dict(model, historyPageKey="thread-2", historyScrollTarget="start", historyNewer=True,
             messages=[dict(row, can_reply=False) for row in model["messages"]],
             selectedConversation=dict(conversations[0], is_group=True, label="Group conversation"))
root.setProperty("viewModel", model)
pump()
assert thread.property("atYBeginning")
assert not find("relayComposeConversationButton").property("visible")
assert find("relayNewerHistoryButton").property("enabled")
assert QMetaObject.invokeMethod(find("relayNewerHistoryButton"), "clicked")
assert controller.requests[-1] == ("relay_history_newer", "")
snapshot("group")
window.close()
print("conversation probe passed")
