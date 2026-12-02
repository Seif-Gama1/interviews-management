"""Instant LAN change notification (UDP broadcast).

Every running copy of the app listens on the same UDP port. When a user saves an action, the app
broadcasts a tiny datagram; the other PCs immediately reload the workbook and refresh their pages
and notifications. The normal 4-second file poll remains as a fallback if UDP is blocked.
"""
import logging
import uuid

from PyQt6.QtCore import QObject, QTimer
from PyQt6.QtNetwork import QAbstractSocket, QHostAddress, QNetworkInterface, QUdpSocket

log = logging.getLogger("unit_dashboard")

PORT = 45873
MAGIC = b"UNIT_DASHBOARD_SYNC_V1"


class LanSync(QObject):
    def __init__(self, store, port: int = PORT, parent=None):
        super().__init__(parent)
        self.store = store
        self.port = port
        self.instance = uuid.uuid4().hex.encode()
        self.socket = QUdpSocket(self)
        self._bound = False

        self._coalesce = QTimer(self)
        self._coalesce.setSingleShot(True)
        self._coalesce.setInterval(100)
        self._coalesce.timeout.connect(self._refresh)

        self._retry = QTimer(self)
        self._retry.setSingleShot(True)
        self._retry.setInterval(600)
        self._retry.timeout.connect(self._refresh)

        store.saved.connect(self.broadcast)

    def start(self) -> None:
        flags = QAbstractSocket.BindFlag.ShareAddress | QAbstractSocket.BindFlag.ReuseAddressHint
        self._bound = self.socket.bind(QHostAddress(QHostAddress.SpecialAddress.AnyIPv4), self.port, flags)
        if self._bound:
            self.socket.readyRead.connect(self._read)
        else:
            log.warning("LAN sync: cannot listen on UDP %s (%s) — using the 4s poll only",
                        self.port, self.socket.errorString())

    def stop(self) -> None:
        self._coalesce.stop()
        self._retry.stop()
        try:
            self.store.saved.disconnect(self.broadcast)
        except (TypeError, RuntimeError):
            pass
        self.socket.close()

    def broadcast(self) -> None:
        """Tell every other device to reload now (datagram is tiny and contains no data)."""
        try:
            payload = MAGIC + b"|" + self.instance
            seen = set()
            for address in self._addresses():
                key = address.toString()
                if key in seen:
                    continue
                seen.add(key)
                self.socket.writeDatagram(payload, address, self.port)
        except Exception:                                    # never abort the save path
            log.exception("lan sync broadcast failed")

    def _addresses(self) -> list[QHostAddress]:
        """Global broadcast plus each IPv4 interface's subnet broadcast address."""
        out = [QHostAddress(QHostAddress.SpecialAddress.Broadcast)]
        for iface in QNetworkInterface.allInterfaces():
            flags = iface.flags()
            if not (flags & QNetworkInterface.InterfaceFlag.IsUp):
                continue
            if not (flags & QNetworkInterface.InterfaceFlag.IsRunning):
                continue
            if flags & QNetworkInterface.InterfaceFlag.IsLoopBack:
                continue
            for entry in iface.addressEntries():
                ip, mask = entry.ip(), entry.netmask()
                if ip.protocol() != QAbstractSocket.NetworkLayerProtocol.IPv4Protocol:
                    continue
                if mask.protocol() != QAbstractSocket.NetworkLayerProtocol.IPv4Protocol:
                    continue
                ipv4, ip_ok = ip.toIPv4Address()
                maskv4, mask_ok = mask.toIPv4Address()
                if not ip_ok or not mask_ok:
                    continue
                out.append(QHostAddress((ipv4 & maskv4) | (~maskv4 & 0xFFFFFFFF)))
        return out

    def _read(self) -> None:
        try:
            while self.socket.hasPendingDatagrams():
                size = self.socket.pendingDatagramSize()
                packet = self.socket.readDatagram(size)[0]
                data = bytes(packet)                          # QByteArray -> bytes
                if not data.startswith(MAGIC + b"|"):
                    continue
                if data.rsplit(b"|", 1)[-1] == self.instance:  # our own broadcast
                    continue
                self._coalesce.start()
                break
        except Exception:                                    # never let a UDP packet kill the app
            log.exception("lan sync read failed")

    def _refresh(self) -> None:
        # A manual refresh right after an action can race the other PC's own save (file locked).
        # Retry shortly; the normal 4-second poll is the final fallback.
        try:
            ok = self.store.poll(force=True)
        except Exception:
            log.exception("lan sync refresh failed")
            ok = False
        if not ok and not self._retry.isActive():
            self._retry.start()
