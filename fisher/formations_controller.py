# SPDX-License-Identifier: GPL-3.0-only
"""Main-stage decisions, with a fresh-screen acknowledgement after every input."""
from dataclasses import dataclass


@dataclass(frozen=True)
class FormationAction:
    name: str
    point: tuple[float, float] | None = None
    end: tuple[float, float] | None = None
    family: str | None = None
    cell: tuple[int, int] | None = None
    reason: str = ""
    pause: bool = False
    destination: tuple[int, int] | None = None


class FormationsController:
    """Only confirmed preparation screens may clear, scroll, or place units."""
    BUFFER_CELL = (0, 2)
    LABELS = {
        "UNKNOWN": "等待確認畫面", "HOME": "遊戲主畫面", "MAP": "主線地圖",
        "PREP": "主線佈陣", "BATTLE": "主線戰鬥", "TRANSITION": "戰鬥切換中",
        "LOSS": "挑戰失敗", "WIN": "挑戰成功",
        "PROGRESS": "推關解鎖獎勵",
    }

    def __init__(self, guide, settings, *, direct_drag=False):
        self.guide = guide
        self.settings = settings
        self.direct_drag = direct_drag
        self.elements = {item["family"]: item["element"].lower() for item in guide.catalog}
        self.reset()

    def reset(self):
        self.started = 0
        self.completed = 0
        self.session_at = None
        self.stage = None
        self.confirmed_stage = None
        self.formation = None
        self.placed = {}
        self.pending = None
        self.pending_at = 0.
        self.next_action_at = 0.
        self.filter = None
        self.reset_swipes = 0
        self.search_swipes = 0
        self.placement_retries = {}
        self.failures = {}
        self.battle_stage = None
        self.result_seen = False
        self.deferred_loss = False
        self.battle_seen = False
        self.clear_required = True
        self.stable_key = None
        self.stable_at = 0.
        self.stable_frames = 0
        self.reason = "等待確認畫面"
        self.unknown_at = None
        self.stage_missing_at = None

    def invalidate(self):
        """After pause or lost focus, reconstruct from the visible board."""
        self.pending = None
        self.placed.clear()
        self.filter = None
        self.clear_required = True
        self.stable_key = None
        self.stable_frames = 0
        self.unknown_at = None
        self.stage_missing_at = None

    def reconfigure(self, settings):
        self.settings = settings
        self.invalidate()

    @staticmethod
    def _pause(reason):
        return FormationAction("PAUSE", reason=reason, pause=True)

    def _tap(self, obs, target, reason):
        point = obs.targets.get(target)
        if point is None:
            return self._pause("操作按鈕尚未確認，已暫停")
        return FormationAction(target, point=point, reason=reason)

    def _limits(self, now):
        if self.settings["continuous"]:
            return None
        if self.session_at is not None and now - self.session_at >= self.settings["max_session_minutes"] * 60:
            return self._pause("已達推關時間上限")
        if self.started >= self.settings["max_casts"] and self.battle_stage is None:
            return self._pause("已達挑戰次數上限")
        return None

    def _plausible_stage(self, current):
        previous = self.battle_stage or self.stage
        if previous is None:
            return True
        if current[0] == previous[0]:
            return previous[1] <= current[1] <= previous[1] + 10
        return current[0] == previous[0] + 1 and current[1] <= 10

    def observe_stage(self, obs, now, *, read_only=False):
        """Settle a screen label and update display-only stage confirmation.

        Return whether the observation is stable. Read-only observations may
        follow manual progress beyond the active session's expected range;
        they never change battle progress, pending actions or session limits.
        """
        key = (obs.state, obs.stage)
        if key != self.stable_key:
            self.stable_key, self.stable_at, self.stable_frames = key, now, 1
            return False
        self.stable_frames += 1
        if self.stable_frames < 2 or now - self.stable_at < .25:
            return False
        if obs.state == "PREP" and (self.stable_frames < 3 or now - self.stable_at < .75):
            return False
        stage = obs.stage
        valid_stage = (isinstance(stage, (tuple, list)) and len(stage) == 2
                       and all(isinstance(value, int) and not isinstance(value, bool)
                               for value in stage)
                       and stage[0] >= 1 and 1 <= stage[1] <= 80)
        if (obs.state in ("PREP", "BATTLE") and valid_stage
                and (read_only or self._plausible_stage(stage))):
            self.confirmed_stage = tuple(stage)
        return True

    def observe(self, obs, now):
        if self.session_at is None:
            self.session_at = now
        limit = self._limits(now)
        if limit:
            return limit
        if not self.observe_stage(obs, now) or now < self.next_action_at:
            return None
        if obs.state == "UNKNOWN":
            if self.unknown_at is None:
                self.unknown_at = now
            if now - self.unknown_at > 30:
                return self._pause("畫面持續無法確認，已暫停")
            self.reason = "等待確認畫面"
            return None
        self.unknown_at = None
        if obs.state in ("BATTLE", "TRANSITION"):
            if (obs.state == "BATTLE" and obs.stage is not None
                    and self._plausible_stage(obs.stage)):
                if (self.battle_stage is not None and obs.stage != self.battle_stage
                        and not self.result_seen):
                    self._record_progress(self.battle_stage, obs.stage)
                self.battle_stage = obs.stage
                self.result_seen = False
            self.battle_seen = True
            self.pending = None
            self.reason = "等待戰鬥結果"
            return None
        if obs.state == "LOSS":
            loss_stage = obs.stage
            if loss_stage is not None and not self._plausible_stage(loss_stage):
                loss_stage = None
            if not self.result_seen:
                stage = loss_stage or self.battle_stage or self.stage
                # Native auto may have advanced beyond the board last arranged.
                # Such a stop gets its first guide attempt before retry limits apply.
                self.deferred_loss = loss_stage is None
                if not self.deferred_loss and stage == self.stage:
                    self.failures[stage] = self.failures.get(stage, 0) + 1
                self.result_seen = True
            stage = loss_stage or self.battle_stage or self.stage
            if (not self.deferred_loss
                    and self.failures.get(stage, 0) > self.settings["formations_retry_limit"]):
                return self._pause("挑戰失敗，已達重試上限")
            if self.pending is not None:
                return self._wait_navigation(now)
            return self._tap(obs, "retry", "返回佈陣並重新挑戰")
        if obs.state == "WIN":
            if not self.result_seen:
                self.completed += 1
                self.result_seen = True
            if self.pending is not None:
                return self._wait_navigation(now)
            return self._tap(obs, "continue", "前往下一關")
        if obs.state == "PROGRESS":
            if self.pending is not None and self.pending.name == "close":
                return self._wait_navigation(now)
            return self._tap(obs, "close", "關閉推關解鎖獎勵")
        if obs.state in ("HOME", "MAP"):
            if self.pending is not None:
                if self.pending.name == "close":
                    self.pending = None
                elif self.pending.name in ("home_battle", "continue") and obs.state == "MAP":
                    self.pending = None
                elif self.pending.name == "retry" and obs.state == "MAP":
                    self.pending = None
                else:
                    return self._wait_navigation(now)
            target = "home_battle" if obs.state == "HOME" else "map_start"
            return self._tap(obs, target, "進入主線佈陣")
        if obs.state != "PREP":
            return None
        if obs.stage is None or not self._plausible_stage(obs.stage):
            if self.stage_missing_at is None:
                self.stage_missing_at = now
            if now - self.stage_missing_at >= 8:
                return self._pause("無法確認目前關卡，已暫停")
            self.reason = "等待確認畫面"
            return None
        self.stage_missing_at = None
        if self.deferred_loss:
            # A dimmed result may hide its stage. Navigate back to preparation
            # before attributing that defeat to an already-applied guide.
            self.deferred_loss = False
            if obs.stage == self.stage:
                self.failures[obs.stage] = self.failures.get(obs.stage, 0) + 1
                if self.failures[obs.stage] > self.settings["formations_retry_limit"]:
                    return self._pause("挑戰失敗，已達重試上限")
        if self.battle_stage is not None:
            if self.pending is not None and self.pending.name == "start" and not self.battle_seen:
                return self._wait_navigation(now)
            if obs.stage != self.battle_stage and not self.result_seen:
                self._record_progress(self.battle_stage, obs.stage)
            elif self.battle_seen and not self.result_seen:
                return self._pause("戰鬥結果尚未確認，已暫停")
            self.battle_stage = None
            self.result_seen = self.battle_seen = False
            self.pending = None
            self.clear_required = True
        limit = self._limits(now)
        if limit:
            return limit
        if self.stage != obs.stage or self.formation is None:
            self.formation = self.guide.get(*obs.stage)
            if self.formation is None:
                return self._pause(f"攻略未收錄 {obs.stage[0]}-{obs.stage[1]}，已暫停")
            self.stage = obs.stage
            self.placed.clear()
            self.pending = None
            self.clear_required = True
            self.filter = None
        if obs.unit_count is None:
            self.reason = "等待確認上陣數量"
            return None
        if self.pending is not None:
            waiting = self._acknowledge(obs, now)
            if waiting is not None or self.pending is not None:
                return waiting
        if self.clear_required:
            if obs.unit_count:
                return self._tap(obs, "clear", "撤回目前所有塔塔")
            self.clear_required = False
            self.placed.clear()
            self.placement_retries.clear()
            self.filter = None
        if obs.unit_count != len(self.placed):
            return self._pause("上陣數量與操作記錄不符，已暫停")
        remaining = [cell for cell in self.formation.cells if cell[2] not in self.placed]
        outside_buffer = [cell for cell in remaining if cell[:2] != self.BUFFER_CELL]
        if outside_buffer and not self.direct_drag:
            # Keep a free front cell for roster drags that would scroll sideways.
            remaining = outside_buffer
        if not remaining:
            if getattr(obs, "auto_locked", False):
                return self._tap(obs, "start", "陣型已確認，開始戰鬥")
            if obs.auto_battle is None:
                return self._pause("無法確認遊戲自動戰鬥設定，已暫停")
            if not obs.auto_battle:
                return self._tap(obs, "auto_toggle", "開啟遊戲內自動戰鬥")
            return self._tap(obs, "start", "陣型已確認，開始戰鬥")
        if self.filter is None or not any(self.elements.get(cell[2]) == self.filter for cell in remaining):
            element = self.elements.get(remaining[0][2])
            if element not in ("water", "fire", "grass", "rock", "lightning"):
                return self._pause("攻略的塔塔屬性尚未確認，已暫停")
            return self._tap(obs, element, "篩選攻略所需塔塔")
        if self.reset_swipes:
            required_families = {family for _, _, family in remaining
                                 if self.elements.get(family) == self.filter}
            visible_families = {card.family for card in obs.roster
                                if not card.equipped and card.confidence >= .70}
            if self.direct_drag and required_families <= visible_families:
                # Use the observed cards; do not assume a filter resets its scroll.
                self.reset_swipes = 0
            else:
                return FormationAction("reset_scroll", (.22, .74), (.88, .74), reason="將角色欄捲回開頭")
        for row, column, family in remaining:
            if self.elements.get(family) != self.filter:
                continue
            cards = [card for card in obs.roster if card.family == family
                     and not card.equipped and card.confidence >= .70]
            if cards:
                card = max(cards, key=lambda item: item.confidence)
                target = obs.grid[row][column]
                horizontal = abs(card.center[0] - target[0])
                vertical = card.center[1] - target[1]
                if (not self.direct_drag and (row, column) != self.BUFFER_CELL
                        and horizontal > vertical * (800 / 360) * .75):
                    return FormationAction("stage", card.center,
                                           obs.grid[self.BUFFER_CELL[0]][self.BUFFER_CELL[1]],
                                           family, self.BUFFER_CELL,
                                           "依攻略拖曳塔塔至網格", destination=(row, column))
                return FormationAction("place", card.center, obs.grid[row][column], family,
                                       (row, column), "依攻略拖曳塔塔至網格")
        if self.search_swipes >= 5:
            missing = ", ".join(cell[2] for cell in remaining if self.elements.get(cell[2]) == self.filter)
            return self._pause("找不到攻略所需塔塔：" + missing)
        return FormationAction("search_scroll", (.86, .74), (.24, .74), reason="尋找攻略所需塔塔")

    def _record_progress(self, previous, current):
        if current[0] == previous[0] and current[1] > previous[1]:
            self.completed += current[1] - previous[1]
        elif current[0] == previous[0] + 1:
            self.completed += 1

    def _wait_navigation(self, now):
        if now - self.pending_at > 8:
            return self._pause("操作後畫面未切換，已暫停")
        self.reason = "等待操作結果"
        return None

    def _acknowledge(self, obs, now):
        action = self.pending
        if action.name == "clear":
            if obs.unit_count == 0:
                self.clear_required = False
                self.placed.clear()
                self.placement_retries.clear()
                self.pending = None
                return None
        elif action.name in ("place", "stage", "relocate"):
            if obs.unit_count == len(self.placed) + 1:
                # The detector verifies the sprite in the requested grid cell.
                if getattr(obs, "placement", None) == (action.family, *action.cell):
                    if action.name == "stage":
                        row, column = action.destination
                        return FormationAction("relocate",
                                               obs.grid[action.cell[0]][action.cell[1]],
                                               obs.grid[row][column], action.family,
                                               action.destination, "依攻略拖曳塔塔至網格")
                    self.placed[action.family] = action.cell
                    self.pending = None
                    self.search_swipes = 0
                    return None
                self.reason = "等待確認塔塔落點"
            elif action.name == "relocate" or obs.unit_count != len(self.placed):
                return self._pause("拖曳後的上陣數量不符，已暫停")
            elif now - self.pending_at > 3:
                retries = self.placement_retries.get(action.family, 0)
                if retries < 2:
                    cards = [card for card in obs.roster if card.family == action.family
                             and not card.equipped and card.confidence >= .70]
                    if cards:
                        card = max(cards, key=lambda item: item.confidence)
                        self.placement_retries[action.family] = retries + 1
                        self.pending = None
                        return FormationAction(action.name, card.center,
                                               obs.grid[action.cell[0]][action.cell[1]],
                                               action.family, action.cell,
                                               "依攻略拖曳塔塔至網格",
                                               destination=action.destination)
        elif action.name == "auto_toggle":
            if obs.auto_battle is True:
                self.pending = None
                return None
        elif action.name in ("water", "fire", "grass", "rock", "lightning", "reset_scroll", "search_scroll"):
            self.pending = None
            return None
        elif action.name in ("home_battle", "map_start", "retry", "continue", "close"):
            self.pending = None
            return None
        elif action.name == "start":
            return self._wait_navigation(now)
        if now - self.pending_at > 5:
            return self._pause("操作結果無法確認，已暫停")
        return None

    def commit(self, action, now):
        self.pending = action
        self.pending_at = now
        cooldown = .65
        if self.direct_drag:
            if action.name in ("place", "stage", "relocate"):
                cooldown = .18
            elif action.name in ("reset_scroll", "search_scroll"):
                cooldown = .22
            else:
                cooldown = .35
        self.next_action_at = now + cooldown
        self.reason = action.reason
        if action.name in ("water", "fire", "grass", "rock", "lightning"):
            self.filter = action.name
            self.reset_swipes = 1 if self.direct_drag else 2
            self.search_swipes = 0
        elif action.name == "reset_scroll":
            self.reset_swipes -= 1
        elif action.name == "search_scroll":
            self.search_swipes += 1
        elif action.name == "start":
            self.started += 1
            self.battle_stage = self.stage
            self.result_seen = self.battle_seen = False
