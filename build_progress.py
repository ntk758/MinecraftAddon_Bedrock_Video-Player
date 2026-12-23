"""アドオンを作っている間の％と残り時間の計算 (Windows 版)。ブラウザ版の web/build_progress.js と同じ手順で、同じテストデータ
(tests/data/build_progress_cases.json) で同じ結果になる。どちらかを変えたら、もう片方も変える。

画面・ファイル・時計には触らない。時刻 (秒) は呼ぶ側が渡す。設計:
docs/superpowers/specs/2026-12-23-build-progress-eta-design.md

段階 (stages) の 1 つは
    {"id": この作成の中の名前, "kind": 種類, "label": 画面の名前のキー, "video": 何本目か (無ければ None),
     "units": 仕事の量 (コマ・秒など。分からなければ None), "key": 履歴の条件, "default": 1 単位あたりの秒の初期値
     (数か {"cpu", "gpu"}), "group": 同じ種類の処理の名前 (None なら、ほかの段階の速さの目安にしない), "frames": 量がその動画のコマ数なら真,
     "device_from": 使った CPU/GPU を知らせる処理の名前 (無ければ "convert"。変換と MMD を描く処理は、別々に選ぶ)}
"""
from __future__ import annotations

import math

# 今の段階の速さは、直近のこの秒数か、その段階で測った時間の RECENT_SHARE の長いほうで測る
RECENT_SECONDS = 10.0
RECENT_SHARE = 0.5
# 速さとして使うのに要る、測った時間 (秒)
MIN_MEASURED = 1.0
# 表示する残り時間を、計算した値へ近づける時定数 (秒)
SMOOTHING_SECONDS = 4.0
# 進捗が届く間隔の何倍まで、届かなくても減らし続けるか (少なくとも MIN_GRACE 秒)
GRACE_GAPS = 2.0
MIN_GRACE = 2.0
# 今回の速さによる初期値の補正の範囲
CORRECTION_RANGE = (0.05, 50.0)
# 同じ種類の処理をまだ測れていないとき、別の種類の処理が速く終わったことでは、これより小さく補正しない。
# 自動パレットの解析は、同じ PC でも場面の数で 10 倍近く変わり、速く終わっても次の変換が速いとは限らない
OTHER_GROUPS_FASTEST = 0.8
# 履歴: 条件ごとに直近の数・覚えておく条件の数
HISTORY_LENGTH = 5
HISTORY_KEYS = 200
# 分の表示を変える、ずれの大きさ (分)
MINUTE_MARGIN = 0.6
LESS_THAN_A_MINUTE_MARGIN = 0.2


def median(values):
    ordered = sorted(values)
    middle = len(ordered) // 2
    return ordered[middle] if len(ordered) % 2 else (ordered[middle - 1] + ordered[middle]) / 2


def _is_rate(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value > 0


def clean_history(data) -> dict:
    """保存してあった履歴のうち、読める分だけ ({条件: [1 単位あたりの秒 (新しい順)]})。壊れていれば空。"""
    if not isinstance(data, dict):
        return {}
    cleaned = {}
    for key, values in data.items():
        rates = [v for v in values if _is_rate(v)][:HISTORY_LENGTH] if isinstance(values, list) else []
        if rates and isinstance(key, str):
            cleaned[key] = rates
    return cleaned


def add_records(history: dict, records) -> dict:
    """履歴に (条件, 1 単位あたりの秒) を足したもの。使った条件は最後に置き、古い条件から忘れる。"""
    result = clean_history(history)
    for key, rate in records:
        if _is_rate(rate):
            result[key] = [rate, *result.pop(key, [])][:HISTORY_LENGTH]
    return dict(list(result.items())[-HISTORY_KEYS:])


def shown_minutes(seconds: float, previous: int | None = None) -> int:
    """画面に出す分。0 は「1 分未満」。前に出した分から少しずれただけでは変えない。"""
    minutes = seconds / 60
    if minutes < 1:
        return 0
    if previous == 0 and minutes < 1 + LESS_THAN_A_MINUTE_MARGIN:
        return 0
    if previous and abs(minutes - previous) <= MINUTE_MARGIN:
        return previous
    return max(1, math.floor(minutes + 0.5))


class BuildProgress:
    """1 回の作成の進み具合。出来事 (begin・report・end など) を受け取り、tick で画面に出す値を返す。"""

    def __init__(self, stages, history=None, now: float = 0.0, videos: int = 1):
        self.stages = [dict(stage) for stage in stages]
        self.history = clean_history(history)
        self.start = now
        self.videos = videos
        self.current = None
        self.left_out = {}      # 始まらなかったので外した段階 (名前 → 段階)
        self.used = {}          # 使った CPU/GPU (知らせた処理 → 名前)
        self.state = "calculating"
        self.percent = None
        self.shown = None
        self.minutes = None
        self.last_tick = now
        self.ended_at = None

    # ---- 出来事

    def _find(self, stage_id):
        return next((s for s in self.stages if s["id"] == stage_id), None)

    def _bring_back(self, stage_id):
        """もう来ないと見て外した段階が、思っていた順番より後に始まった: 今の段階の次に戻す (時間を、ほかの段階の分にしない)。"""
        stage = self.left_out.pop(stage_id, None)
        if stage is not None:
            after = [i for i, s in enumerate(self.stages) if s is self.current or "ended" in s]
            self.stages.insert(after[-1] + 1 if after else 0, stage)
        return stage

    def begin(self, stage_id, now):
        stage = self._find(stage_id) or self._bring_back(stage_id)
        if stage is None or "ended" in stage:
            return
        if self.current is not None and self.current is not stage:
            self.end(self.current["id"], now)
        # 前に並べた段階のうち、始まらなかったもの (音声の無い動画の音声など) は、もう来ないので外す。別の動画の分は残す
        place = self.stages.index(stage)
        kept = [s for i, s in enumerate(self.stages)
                if i >= place or "began" in s or "since" in s
                or (stage["video"] is not None and s["video"] != stage["video"])]
        self.left_out.update((s["id"], s) for s in self.stages if s not in kept)
        self.stages = kept
        # 裏で先に始まっていた仕事 (background) は、その時から数える
        stage["began"] = stage.get("since", now)
        stage["samples"] = [(stage["began"], 0)]
        self.current = stage

    def background(self, stage_id, since):
        """ほかの段階と同時に進む仕事 (ブラウザ版の Python の読み込み) が since から始まっている。"""
        stage = self._find(stage_id)
        if stage is not None:
            stage["since"] = since

    def report(self, stage_id, done, total, now):
        stage = self._find(stage_id) or self.left_out.get(stage_id)
        if stage is None or "ended" in stage:
            return
        if stage is not self.current:
            self.begin(stage_id, now)
        if total:
            stage["units"] = total
            if stage.get("frames"):
                # 本当のコマ数が分かった: 同じ動画の、まだ始まっていない段階も直す (途中で切れた動画など)
                for other in self.stages:
                    if other.get("frames") and other["video"] == stage["video"] and "began" not in other:
                        other["units"] = total
        elif stage["units"] is not None and done > stage["units"]:
            stage["units"] = done
        if done > stage["samples"][-1][1]:
            stage["samples"].append((now, done))

    def end(self, stage_id, now):
        stage = self._find(stage_id)
        if stage is None or "ended" in stage:
            return
        stage["ended"] = now
        if "since" in stage:
            stage.setdefault("began", stage["since"])
        if stage is self.current:
            self.current = None

    def update(self, stage_id, changes):
        """作り始めた後に分かったこと (量・条件) を入れる。数えた量があれば、そちらを使う。"""
        stage = self._find(stage_id) or self.left_out.get(stage_id)
        if stage is not None and "ended" not in stage and len(stage.get("samples", ())) < 2:
            stage.update(changes)
            self._name_device(stage)

    def device(self, name, source="convert"):
        """処理 source が実際に使った CPU/GPU。その処理の、まだ終わっていない段階の条件に入れる。"""
        self.used[source] = name
        for stage in self.stages:
            self._name_device(stage)

    def _name_device(self, stage):
        """条件の最後が "-" (関係ない) でなければ、使った CPU/GPU にする。"""
        name = self.used.get(stage.get("device_from", "convert"))
        head, _, tail = stage["key"].rpartition("|")
        if name is not None and "ended" not in stage and head and tail != "-":
            stage["key"] = f"{head}|{name}"

    def drop_video(self, video, now):
        """作れなかった動画の残りの段階を外す。"""
        if self.current is not None and self.current["video"] == video:
            self.current = None
        self.stages = [s for s in self.stages if s["video"] != video or "ended" in s]
        self.left_out = {name: s for name, s in self.left_out.items() if s["video"] != video}

    def finish(self, now):
        self._close("done", now)

    def stop(self, now):
        self._close("stopped", now)

    def _close(self, state, now):
        if state == "done" and self.current is not None:
            self.end(self.current["id"], now)
        self.state, self.ended_at, self.shown, self.minutes = state, now, None, None

    # ---- 見込み

    @staticmethod
    def _default(stage):
        default = stage["default"]
        if isinstance(default, dict):
            return default["gpu" if stage["key"].endswith("|gpu") else "cpu"]
        return default

    def _past(self, key):
        """同じ条件の直近の速さ (この作成で終わった段階も入れる)。まだどちらを使うか分からない「自動」は、後に使ったほうの条件で探す。"""
        if key.endswith("|auto"):
            names = [f"{key[:-len('auto')]}{name}" for name in ("cpu", "gpu")]
            known = [k for k in self.history if k in names]
            key = known[-1] if known else key
        return [*(rate for used, rate in reversed(self.records()) if used == key), *self.history.get(key, [])][:HISTORY_LENGTH]

    def _measured(self, stage):
        """今回測った (秒, 量)。終わった段階は全部、今の段階は最初の知らせから後 (準備の時間で、後の段階を見込みすぎない)。"""
        if "began" not in stage:
            return 0.0, 0
        if "ended" in stage:
            return stage["ended"] - stage["began"], stage["units"] or 0
        first, last = stage["samples"][1:2], stage["samples"][-1]
        return (last[0] - first[0][0], last[1] - first[0][1]) if first else (0.0, 0)

    def _correction(self, group):
        """初期値に掛ける、今回の速さ。同じ種類の処理で測れていればそれだけで、無ければ全体で。測れていなければ None。"""
        for groups, fastest in (((group,), CORRECTION_RANGE[0]), (None, OTHER_GROUPS_FASTEST)):
            actual = expected = 0.0
            for stage in self.stages:
                default = self._default(stage)
                seconds, units = self._measured(stage)
                if default and units and stage["group"] is not None and (groups is None or stage["group"] in groups):
                    actual += seconds
                    expected += default * units
            if actual >= MIN_MEASURED and expected > 0:
                return min(max(actual / expected, fastest), CORRECTION_RANGE[1])
        return None

    def _estimate(self, stage):
        """段階の全体の見込み (秒)。材料が無ければ None。"""
        if stage["units"] is None:
            return None
        past = self._past(stage["key"])
        if past:
            return median(past) * stage["units"]
        default, correction = self._default(stage), self._correction(stage["group"])
        return None if default is None or correction is None else default * stage["units"] * correction

    @staticmethod
    def _recent_rate(samples):
        """samples ([(時刻, 済んだ数)]) の、直近の 1 単位あたりの秒。測った時間が足りなければ None。"""
        if len(samples) < 2 or samples[-1][0] - samples[0][0] < MIN_MEASURED:
            return None
        when, done = samples[-1]
        since = when - max(RECENT_SECONDS, (when - samples[0][0]) * RECENT_SHARE)
        base = samples[0]
        for sample in reversed(samples[:-1]):
            if sample[0] <= since:
                base = sample
                break
        return (when - base[0]) / (done - base[1])

    def _current_remaining(self, now):
        """(今の段階の残り秒か None, 進捗が止まっているか)。"""
        stage = self.current
        if stage["units"] is None:
            return None, False
        # 速さは、最初の知らせから後で測る (始まってから最初の知らせまでには、モデルの読み込みなどの準備が入っている)
        samples = stage["samples"][1:]
        rate = self._recent_rate(samples)
        if rate is None:
            estimate, spent = self._estimate(stage), now - stage["began"]
            # 知らせが 1 つしか無い間は見込みを使い、見込みが無いか、もう過ぎていれば、始まりからの速さで測る
            if estimate is None or (spent > estimate and samples):
                samples = stage["samples"]
                rate = self._recent_rate(samples)
                if rate is not None and estimate is not None:
                    # 長い準備の後の最初の 1 コマで、残りを何十倍にも見込まない: 済んだ割合だけ、今回の速さを信じる
                    share = min(1.0, samples[-1][1] / stage["units"])
                    rate = share * rate + (1 - share) * estimate / stage["units"]
            if rate is None:
                return (None, False) if estimate is None else (max(0.0, estimate - spent), spent > estimate)
        when, done = samples[-1]
        grace = max(MIN_GRACE, GRACE_GAPS * (when - samples[0][0]) / (len(samples) - 1))
        silent = now - when
        return max(0.0, (stage["units"] - done) * rate - min(silent, grace)), silent > grace

    def remaining(self, now):
        """(残り秒か None, 進捗が止まっているか)。"""
        total, stalled = 0.0, False
        if self.current is not None:
            total, stalled = self._current_remaining(now)
            if total is None:
                return None, False
        for stage in self.stages:
            if "ended" in stage or stage is self.current:
                continue
            estimate = self._estimate(stage)
            if estimate is None:
                return None, False
            if "since" in stage:
                # 裏で進んでいる: 前の段階の間に終わる分は待たない
                estimate = max(0.0, estimate - (now - stage["since"]) - total)
            total += estimate
        return total, stalled

    # ---- 画面に出す値

    def _shown_stage(self):
        """名前を出す段階: 今の段階。段階の間なら次の段階、もう無ければ最後の段階。"""
        if self.current is not None:
            return self.current
        waiting = next((s for s in self.stages if "ended" not in s and "since" not in s), None)
        return waiting or (self.stages[-1] if self.stages else None)

    def tick(self, now) -> dict:
        elapsed = (self.ended_at if self.ended_at is not None else now) - self.start
        if self.state in ("calculating", "running"):
            raw, stalled = self.remaining(now)
            step = max(0.0, now - self.last_tick)
            self.last_tick = now
            if raw is not None:
                if self.shown is None:
                    self.shown = raw
                else:
                    passed = 0.0 if stalled else step
                    self.shown = max(0.0, self.shown - passed)
                    self.shown += (raw - self.shown) * (1 - math.exp(-step / SMOOTHING_SECONDS))
                self.state = "running"
                whole = elapsed + self.shown
                percent = math.floor(100 * elapsed / whole) if whole > 0 else 0
                self.percent = max(self.percent or 0, min(99, percent))
                self.minutes = shown_minutes(self.shown, self.minutes)
        elif self.state == "done":
            self.percent = 100
        stage = self._shown_stage() if self.ended_at is None else None
        return {"state": self.state, "percent": self.percent, "seconds": self.shown, "minutes": self.minutes,
                "elapsed": elapsed, "label": stage["label"] if stage else None,
                "video": stage["video"] if stage else None, "videos": self.videos}

    def records(self):
        """履歴に書く (条件, 1 単位あたりの秒)。終わった段階だけ。"""
        result = []
        for stage in self.stages:
            if "ended" in stage and "began" in stage and stage["units"]:
                seconds = stage["ended"] - stage["began"]
                if seconds > 0 and not stage["key"].endswith("|auto"):
                    result.append((stage["key"], seconds / stage["units"]))
        return result
