import os, struct, glob, numpy as np
from concurrent.futures import ThreadPoolExecutor

SKIP_FILE_EXT = (".assets", ".resS", ".pak", ".bundle", ".bank", ".wem", ".ubulk")
SKIP_PATH_PREFIX = ("/dev/", "/memfd:", "/SYSV", "/dmabuf", "/proc/")


class Proc:
    """进程内存访问。snapshot() 一次性把堆区读入内存，后续扫描全在本地数组上做。"""

    def __init__(self, pid):
        self.pid = pid
        self.fd = os.open(f"/proc/{pid}/mem", os.O_RDONLY)
        self.regions = []
        for line in open(f"/proc/{pid}/maps"):
            p = line.split()
            rng, perms = p[0], p[1]
            if not perms.startswith("r"):
                continue
            a, b = [int(x, 16) for x in rng.split("-")]
            self.regions.append((a, b, perms, " ".join(p[5:])))
        self._snap = None

    def read(self, addr, size):
        try:
            return os.pread(self.fd, size, addr)
        except OSError:
            return b""

    def u64(self, addr):
        b = self.read(addr, 8)
        return struct.unpack("<Q", b)[0] if len(b) == 8 else None

    def u32(self, addr):
        b = self.read(addr, 4)
        return struct.unpack("<i", b)[0] if len(b) == 4 else None

    def ustr(self, addr, maxlen=200):
        """读 System.String（UTF-16）：长度在 +0x10，字符在 +0x14"""
        if not addr or addr > 0x7FFFFFFFFFFF:
            return None
        n = self.u32(addr + 0x10)
        if not n or n < 0 or n > maxlen:
            return None
        b = self.read(addr + 0x14, n * 2)
        if len(b) != n * 2:
            return None
        try:
            return b.decode("utf-16-le")
        except UnicodeDecodeError:
            return None

    def cstr(self, addr, maxlen=128):
        if not addr or addr > 0x7FFFFFFFFFFF:
            return None
        b = self.read(addr, maxlen)
        z = b.find(b"\0")
        if 0 < z < 100 and all(32 <= c < 127 for c in b[:z]):
            return b[:z].decode()
        return None

    @staticmethod
    def _skip(name):
        return name.startswith(SKIP_PATH_PREFIX) or any(name.endswith(e) for e in SKIP_FILE_EXT)

    def heap_regions(self):
        return [(a, b, p, n) for a, b, p, n in self.regions
                if "w" in p and not self._skip(n)]

    def meta_regions(self):
        out = []
        for a, b, p, n in self.regions:
            if self._skip(n):
                continue
            if "GameAssembly" in n or "global-metadata" in n or "w" in p:
                out.append((a, b, p, n))
        return out

    def snapshot(self, regions=None):
        """并行读入所有可读区段；返回 [(addr, np.uint8 视图)]"""
        regs = regions if regions is not None else self.regions
        regs = [r for r in regs if not self._skip(r[3])]
        chunks = {}

        def pull(r):
            a, b = r[0], r[1]
            try:
                data = os.pread(self.fd, b - a, a)
            except OSError:
                return None
            return (a, data) if data else None

        with ThreadPoolExecutor(16) as ex:
            for res in ex.map(pull, regs):
                if res:
                    chunks[res[0]] = res[1]
        self._snap = chunks
        self._snap_regions = regs
        return chunks

    def _buffer(self):
        if self._snap is None:
            self.snapshot()
        return self._snap

    def scan_bytes(self, needle, regions=None):
        buf = self._buffer()
        allow = None if regions is None else {r[0] for r in regions}
        hits = []
        for a, data in buf.items():
            if allow is not None and a not in allow:
                continue
            i = data.find(needle)
            while i != -1:
                hits.append(a + i)
                i = data.find(needle, i + 1)
        return hits


    def scan_exact(self, value):
        """单值精确扫描（纯向量化，无 Python 逐点循环）"""
        out = []
        v = np.uint64(value)
        for a, data in self._buffer().items():
            n = len(data) // 8 * 8
            arr = np.ndarray(shape=(n // 8,), dtype="<u8", buffer=data[:n])
            pos = np.flatnonzero(arr == v)
            if pos.size:
                out.extend((a + pos * 8).tolist())
        return out

    def scan_values_multi(self, values):
        """一次遍历找出所有等于 values 中任一值的 8 字节位置。
        按高 32 位分组做向量比较（组数极少），比 isin/区间过滤都快。"""
        values = set(values)
        if not values:
            return {}
        hi_groups = {}
        for v in values:
            hi_groups.setdefault(v >> 32, set()).add(v)
        found = {}
        for a, data in self._buffer().items():
            n = len(data) // 8 * 8
            arr = np.ndarray(shape=(n // 8,), dtype="<u8", buffer=data[:n])
            hi = (arr >> np.uint64(32))
            for h, vals in hi_groups.items():
                m = (hi == np.uint64(h))
                if not m.any():
                    continue
                pos = np.flatnonzero(m)
                for i in pos:
                    v = int(arr[i])
                    if v in vals:
                        found[a + int(i) * 8] = v
        return found

    def scan_u64(self, value, regions=None):
        addrs = sorted(self.scan_values_multi({value}).keys())
        if regions is None:
            return addrs
        return [a for a in addrs if any(r[0] <= a < r[1] for r in regions)]


def find_pid_by_module(modname):
    for p in glob.glob("/proc/[0-9]*/maps"):
        try:
            if modname in open(p).read():
                return int(p.split("/")[2])
        except Exception:
            continue
    return None


class Game:
    """高层封装：一次全量建「指向元数据区的指针」索引，之后所有类查询都是毫秒级"""

    def __init__(self, modname="GameAssembly.dll"):
        self.pid = find_pid_by_module(modname)
        if not self.pid:
            raise RuntimeError("游戏未运行")
        self.p = Proc(self.pid)
        self.p.snapshot()
        self._klass = {}
        anchor = self.p.scan_bytes(b"probabilityCorrectionSlotList\0")
        self._meta_regs = [(a, b) for a, b, p, n in self.p.regions
                           if any(a <= h < b for h in anchor)]
        lo = min(a for a, b in self._meta_regs)
        hi = max(b for a, b in self._meta_regs)
        self._meta_lo, self._meta_hi = lo, hi
        addrs, vals = [], []
        for a, data in self.p._buffer().items():
            n = len(data) // 8 * 8
            arr = np.ndarray(shape=(n // 8,), dtype="<u8", buffer=data[:n])
            m = (arr >= lo) & (arr < hi)
            if m.any():
                pos = np.flatnonzero(m)
                addrs.append(a + pos * 8)
                vals.append(arr[pos])
        self._ref_addr = np.concatenate(addrs) if addrs else np.array([], dtype="<u8")
        self._ref_val = np.concatenate(vals) if vals else np.array([], dtype="<u8")

    def refs_of(self, saddr):
        if self._ref_val.size == 0:
            return []
        m = (self._ref_val == np.uint64(saddr))
        return self._ref_addr[m].tolist()

    def klass_many(self, typenames):
        for t in typenames:
            if t in self._klass:
                continue
            found, seen = [], set()
            hits = []
            for a, b in self._meta_regs:          # 只扫元数据区段（几 MB），不碰 1.3GB 堆
                data = self.p.read(a, b - a)
                i = data.find(t.encode() + b"\0")
                while i != -1:
                    hits.append(a + i)
                    i = data.find(t.encode() + b"\0", i + 1)
            for saddr in hits:
                for ref in self.refs_of(saddr):
                    k = ref - 0x10
                    if k in seen:
                        continue
                    if self.p.cstr(self.p.u64(k + 0x10) or 0) == t:
                        seen.add(k)
                        found.append((k, self.p.cstr(self.p.u64(k + 0x18) or 0)))
            self._klass[t] = found
        return {t: self._klass[t] for t in typenames}

    def klass(self, typename):
        return self.klass_many([typename])[typename]

    def objects(self, klass):
        return self.p.scan_exact(klass)


def read_list_int(proc, list_addr):
    if not list_addr:
        return []
    items = proc.u64(list_addr + 0x10)
    size = proc.u32(list_addr + 0x18)
    if not items or not size or size < 0 or size > 200000:
        return []
    ln = proc.u32(items + 0x18) or 0
    data = proc.read(items + 0x20, ln * 4)
    return np.frombuffer(data, dtype="<i4").tolist() if data else []
