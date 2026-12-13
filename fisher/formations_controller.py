# SPDX-License-Identifier: GPL-3.0-only
"""Main-stage decisions, with a fresh-screen acknowledgement after every input."""
from dataclasses import dataclass
from .formations_data import STAGES_PER_CHAPTER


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
    form: str | None = None


class FormationsController:
    """Only confirmed preparation screens may clear, scroll, or place units."""
    BUFFER_CELL = (0, 2)
    MANUAL_WAIT_REASON = '等待手動調整佈陣；請在遊戲中開始戰鬥'
    LABELS = {
        "UNKNOWN": "等待確認畫面", "HOME": "遊戲主畫面", "MAP": "主線地圖",
        "PREP": "主線佈陣", "BATTLE": "主線戰鬥", "TRANSITION": "戰鬥切換中",
        "LOSS": "挑戰失敗", "WIN": "挑戰成功",
        "UNDERFILLED": "主線佈陣",
        "PROGRESS": "推關解鎖獎勵",
    }

    def __init__(self, guide, settings, *, direct_drag=False):
        self.guide = guide
        self.settings = settings
        self.direct_drag = direct_drag
        self.elements = {item["family"]: item["element"].lower() for item in guide.catalog}
        self._form_families = {
            item['form'] + (':glitter' if item.get('glitter') else ''): item['family']
            for item in guide.catalog if isinstance(item.get('form'), str)}
        self.reset()

    def reset(self):
        self.started = 0
        self.completed = 0
        self.session_at = None
        self.session_start_stage = None
        self.stage = None
        self.confirmed_stage = None
        self.formation = None
        self.placed = {}
        self._placed_forms = {}
        self.observed_forms = {}
        self.verified_placements = {}
        self.verified_stage = None
        self.verified_source_id = ''
        self.verified_source_url = ''
        self.verification_current = False
        self.pending = None
        self.pending_at = 0.
        self.next_action_at = 0.
        self.filter = None
        self.reset_swipes = 0
        self.search_swipes = 0
        self.roster_right_swipes = 0
        self.search_returning_left = False
        self.scroll_signature = None
        self.scroll_stable_at = None
        self.placement_retries = {}
        self.filter_retries = 0
        self.rebuild_attempts = {}
        self.failures = {}
        self.guide_attempted_stage = None
        self.alternative_attempted_stage = None
        self.alternative_pending_stage = None
        self.using_alternative = False
        self.using_third = False
        self.manual_rebuild = False
        self.third_attempted_stage = None
        self.last_started_cells = None
        self.confirmed_failed_boards = set()
        self.unattributed_loss = False
        self.failure_recovery = False
        self.manual_intervention = False
        self.manual_resume_stage_check = False
        self.manual_stage = None
        self.manual_board_seen = False
        self.manual_unread_battle = False
        self.manual_attempt_stage = None
        self._manual_retry_sent = False
        self._manual_failure_counted = False
        self._manual_progress_stage = None
        self._manual_previous_win = False
        self.battle_stage = None
        self.battle_returned_to_map = False
        self.result_seen = False
        self.deferred_loss = False
        self.battle_seen = False
        self.result_pending_at = None
        self.clear_required = True
        self.clear_retries = 0
        self.stable_key = None
        self.stable_at = 0.
        self.stable_frames = 0
        self.reason = "等待確認畫面"
        self.unknown_at = None
        self.stage_missing_at = None
        self.waiting_for_recovery = False
        self.input_recovery_at = None

    def invalidate(self):
        """After pause or lost focus, reconstruct from the visible board."""
        self.result_pending_at = None
        self.pending = None
        self.placed.clear()
        self._placed_forms.clear()
        self.verification_current = False
        self.filter = None
        self.clear_required = True
        self.clear_retries = 0
        self.stable_key = None
        self.stable_frames = 0
        self.unknown_at = None
        self.stage_missing_at = None
        self.waiting_for_recovery = False
        self.input_recovery_at = None

    def reconfigure(self, settings):
        self.settings = settings
        self.invalidate()

    def _hold(self, reason):
        """Keep observing without inputs; only explicit limits disarm a session."""
        self.verification_current = False
        self.waiting_for_recovery = True
        self.reason = reason
        return None

    def _pause(self, reason):
        self.verification_current = False
        return FormationAction("PAUSE", reason=reason, pause=True)

    def _tap(self, obs, target, reason):
        point = obs.targets.get(target)
        if point is None:
            return self._hold("操作按鈕尚未確認，持續等待")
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

    def _card_form(self, card):
        """Keep a recognised form only when its catalog family also agrees."""
        family = getattr(card, 'family', None)
        form = getattr(card, 'form', None)
        if (isinstance(family, str) and family in self.elements
                and getattr(card, 'confidence', 0.) >= .70 and isinstance(form, str)
                and self._form_families.get(form) == family):
            return form
        return None

    def _remember_forms(self, cards):
        trusted = {}
        for card in cards:
            form = self._card_form(card)
            if form is None:
                continue
            previous = trusted.get(card.family)
            if previous is None or card.confidence > previous.confidence:
                trusted[card.family] = card
        for family, card in trusted.items():
            self.observed_forms[family] = card.form
            verified = self.verified_placements.get(family)
            if verified and verified['form'] is not None and verified['form'] != card.form:
                self.verification_current = False

    def _complete_verification(self):
        """Publish a copy only after every requested cell was acknowledged."""
        if self.formation is None or self.stage is None:
            return
        expected = {family: (row, column) for row, column, family in self.formation.cells}
        if self.placed != expected or set(self._placed_forms) != set(expected):
            return
        self.verified_placements = {
            family: {'row': row, 'column': column, 'form': self._placed_forms[family]}
            for family, (row, column) in expected.items()}
        self.verified_stage = tuple(self.stage)
        self.verified_source_id = getattr(self.formation, 'source_id', '') or ''
        self.verified_source_url = getattr(self.formation, 'url', '') or ''
        self.verification_current = True

    def observe_stage(self, obs, now, *, read_only=False):
        """Settle a screen label and update display-only stage confirmation.

        Return whether the observation is stable. Read-only observations may
        follow manual progress beyond the active session's expected range;
        they never change battle progress, pending actions or session limits.
        """
        if obs.state == 'PREP':
            # Family appearance is global metadata: a trustworthy card can be
            # remembered before the independently checked stage label settles.
            self._remember_forms(getattr(obs, 'roster', ()))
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
            if not read_only and self.session_start_stage is None:
                self.session_start_stage = tuple(stage)
            if self.verified_stage is not None and self.verified_stage != tuple(stage):
                self.verification_current = False
        return True

    def observe(self, obs, now):
        if self.session_at is None:
            self.session_at = now
        limit = self._limits(now)
        if limit:
            return limit
        if not self.observe_stage(obs, now) or now < self.next_action_at:
            return None
        self.waiting_for_recovery = False
        if self.input_recovery_at is not None:
            if obs.state in ("UNKNOWN", "TRANSITION") or now - self.input_recovery_at < 1.:
                return self._hold("操作結果未確認，重新確認畫面")
            if obs.state == "PREP" and (obs.unit_count is None or obs.targets.get("clear") is None):
                return self._hold("操作結果未確認，重新確認畫面")
            # invalidate() discarded the uncertain touch. A fresh confirmed
            # preparation now follows the normal empty-board rebuild, never
            # a replay of the drag that may already have reached the phone.
            self.input_recovery_at = None
        if obs.state == 'UNDERFILLED':
            # Only a battle start initiated by us or by the user in manual
            # recovery may accept this specific incomplete-team prompt.
            if ((self.pending is not None and self.pending.name in ('start', 'confirm_underfilled'))
                    or self.manual_intervention):
                if self.pending is not None and self.pending.name == 'confirm_underfilled' and now-self.pending_at < 2.:
                    return None
                return self._tap(obs, 'confirm_underfilled', '等待戰鬥結果')
            return None
        if self.manual_intervention or self.failure_recovery:
            action = self._observe_failure_recovery(obs, now)
            if (action is not None or obs.state != 'PREP'
                    or self.manual_intervention or self.failure_recovery):
                return action
        if obs.state == "UNKNOWN":
            if self.unknown_at is None:
                self.unknown_at = now
            if now - self.unknown_at > 30:
                return self._hold("畫面持續無法確認，持續等待")
            self.reason = "等待確認畫面"
            return None
        self.unknown_at = None
        if obs.state != 'PREP':
            self.result_pending_at = None
        if obs.state in ("BATTLE", "TRANSITION"):
            if self.manual_rebuild and obs.state == 'BATTLE':
                self.manual_rebuild = False
                self.manual_attempt_stage = tuple(obs.stage) if obs.stage else self.stage
            if (obs.state == "BATTLE" and obs.stage is not None
                    and self._plausible_stage(obs.stage)):
                if (self.battle_stage is not None and obs.stage != self.battle_stage
                        and not self.result_seen):
                    self._record_progress(self.battle_stage, obs.stage)
                self.battle_returned_to_map = False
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
            self.unattributed_loss = True
            if (loss_stage is not None and tuple(loss_stage) == self.battle_stage
                    and tuple(loss_stage) == self.confirmed_stage):
                self._record_failed_board(tuple(loss_stage))
            attempted_guide = loss_stage is not None and self._has_attempted_guide(loss_stage)
            manual_attempt = loss_stage is not None and self.manual_attempt_stage == tuple(loss_stage)
            alternative = (self._next_alternative(loss_stage)
                           if attempted_guide and not manual_attempt else None)
            self.alternative_pending_stage = tuple(loss_stage) if alternative is not None else None
            self.manual_intervention = bool(loss_stage is not None and alternative is None
                                            and (attempted_guide or manual_attempt))
            self.failure_recovery = not self.manual_intervention
            self.manual_stage = loss_stage or self.battle_stage or self.stage
            self.manual_board_seen = False
            self._manual_retry_sent = False
            self._manual_failure_counted = False
            self._manual_progress_stage = self.battle_stage
            self._manual_previous_win = self.result_seen
            self.pending = None
            self.placed.clear()
            self._placed_forms.clear()
            self.placement_retries.clear()
            self.filter = None
            self.clear_required = True
            self.clear_retries = 0
            self.verification_current = False
            self.deferred_loss = False
            self.result_seen = True
            if loss_stage is not None:
                self._record_manual_progress(tuple(loss_stage))
                self._count_manual_failure(tuple(loss_stage))
            return self._observe_failure_recovery(obs, now)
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
            self.result_pending_at = None
            if obs.state == "MAP" and self.battle_stage is not None:
                self.battle_returned_to_map = True
            if self.pending is not None:
                if now - self.pending_at >= 8 or self.pending.name == "start":
                    self.pending = None
                elif self.pending.name == "close":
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
                return self._hold("無法確認目前關卡，持續等待")
            self.reason = "等待確認畫面"
            return None
        self.stage_missing_at = None
        if self.battle_stage is not None:
            if self.pending is not None and self.pending.name == "start" and not self.battle_seen:
                return self._wait_navigation(now)
            if obs.stage != self.battle_stage and not self.result_seen:
                self._record_progress(self.battle_stage, obs.stage)
            elif self.battle_seen and not self.result_seen and not self.battle_returned_to_map:
                # A battle interruption or transition may briefly expose
                # preparation. Hold input until battle or result is confirmed.
                if self.result_pending_at is None:
                    self.result_pending_at = now
                if now-self.result_pending_at < 8.:
                    self.reason = "等待戰鬥結果"
                    return None
                return self._hold("戰鬥結果尚未確認，持續等待")
            self.result_pending_at = None
            self.battle_stage = None
            self.battle_returned_to_map = False
            self.result_seen = self.battle_seen = False
            self.pending = None
            self.clear_required = True
            self.clear_retries = 0
        limit = self._limits(now)
        if limit:
            return limit
        if self.stage != obs.stage or self.formation is None:
            self.formation = self.guide.get(*obs.stage)
            if self.formation is None:
                return self._hold(f"攻略未收錄 {obs.stage[0]}-{obs.stage[1]}，持續等待")
            self.stage = obs.stage
            self.using_alternative = False
            self.using_third = False
            self.placed.clear()
            self._placed_forms.clear()
            self.verification_current = False
            self.pending = None
            self.clear_required = True
            self.clear_retries = 0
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
            self._placed_forms.clear()
            self.verification_current = False
            self.placement_retries.clear()
            self.filter = None
        if obs.unit_count != len(self.placed):
            self.verification_current = False
            return self._hold("上陣數量與操作記錄不符，持續等待")
        remaining = [cell for cell in self.formation.cells if cell[2] not in self.placed]
        outside_buffer = [cell for cell in remaining if cell[:2] != self.BUFFER_CELL]
        if outside_buffer and not self.direct_drag:
            # Keep a free front cell for roster drags that would scroll sideways.
            remaining = outside_buffer
        if not remaining:
            if self.manual_rebuild:
                self.manual_rebuild = False
                self.manual_intervention = True
                self.manual_board_seen = True
                self.manual_stage = tuple(self.stage)
                self.reason = self.MANUAL_WAIT_REASON
                return None
            if getattr(obs, "auto_locked", False):
                return self._tap(obs, "start", "陣型已確認，開始戰鬥")
            if obs.auto_battle is None:
                return self._hold("無法確認遊戲自動戰鬥設定，持續等待")
            if not obs.auto_battle:
                return self._tap(obs, "auto_toggle", "開啟遊戲內自動戰鬥")
            return self._tap(obs, "start", "陣型已確認，開始戰鬥")
        if self.filter is None or not any(self.elements.get(cell[2]) == self.filter for cell in remaining):
            element = self.elements.get(remaining[0][2])
            if element not in ("water", "fire", "grass", "rock", "lightning"):
                return self._hold("攻略的塔塔屬性尚未確認，持續等待")
            return self._tap(obs, element, "篩選攻略所需塔塔")
        if self.reset_swipes:
            required_families = {family for _, _, family in remaining
                                 if self.elements.get(family) == self.filter}
            visible_families = {card.family for card in obs.roster
                                if not card.equipped and card.confidence >= .70}
            if self.direct_drag and required_families & visible_families:
                # Place visible targets first. Keep the reset budget if other
                # targets may still be hidden earlier in the roster.
                if required_families <= visible_families:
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
                                           "依攻略拖曳塔塔至網格", destination=(row, column),
                                           form=self._card_form(card))
                return FormationAction("place", card.center, obs.grid[row][column], family,
                                       (row, column), "依攻略拖曳塔塔至網格",
                                       form=self._card_form(card))
        if self.direct_drag and self.search_swipes >= 5 and not self.search_returning_left:
            self.search_returning_left = True
            self.reset_swipes = self.roster_right_swipes
            if self.reset_swipes:
                return FormationAction("reset_scroll", (.22, .74), (.88, .74),
                                       reason="將角色欄捲回開頭")
        if self.search_swipes >= 5 or self.search_returning_left:
            missing = ", ".join(cell[2] for cell in remaining if self.elements.get(cell[2]) == self.filter)
            return self._hold("找不到攻略所需塔塔：" + missing)
        return FormationAction("search_scroll", (.86, .74), (.24, .74), reason="尋找攻略所需塔塔")

    def _has_attempted_guide(self, stage):
        """Native continuation retains the board across stage labels."""
        attempted_stage = self.guide_attempted_stage
        if attempted_stage is None:
            return False
        if attempted_stage == tuple(stage):
            return True
        attempted = self.guide.get(*attempted_stage)
        current = self.guide.get(*stage)
        # Evolution and source metadata do not change the playable board.
        return (attempted is not None and current is not None
                and set(attempted.cells) == set(current.cells))

    def _alternative(self, stage):
        get_alternative = getattr(self.guide, 'get_alternative', None)
        if stage is None or get_alternative is None:
            return None
        alternative = get_alternative(*stage)
        primary = self.guide.get(*stage)
        if alternative is None or primary is None or set(alternative.cells) == set(primary.cells):
            return None
        return alternative

    def _has_attempted_alternative(self, stage):
        attempted_stage = self.alternative_attempted_stage
        if attempted_stage is None:
            return False
        attempted = self._alternative(attempted_stage)
        current = self._alternative(stage)
        return (attempted is not None and current is not None
                and set(attempted.cells) == set(current.cells))

    def _next_alternative(self, stage):
        alternative = self._alternative(stage)
        if alternative is not None and not self._has_attempted_alternative(stage):
            return alternative
        get_third = getattr(self.guide, 'get_third', None)
        third = get_third(*stage) if get_third and stage else None
        if third is None:
            return None
        if self.third_attempted_stage is not None:
            previous = get_third(*self.third_attempted_stage)
            if previous is not None and set(previous.cells) == set(third.cells):
                return None
        if alternative is not None and set(third.cells) == set(alternative.cells):
            return None
        return third

    def select_manual_formation(self, stage, index, already_matches=False):
        """Rebuild a selected guide only from the confirmed manual-wait screen."""
        if (not self.manual_intervention or not self.manual_board_seen
                or tuple(stage) != self.confirmed_stage or tuple(stage) != self.manual_stage):
            return False
        get_third = getattr(self.guide, 'get_third', None)
        boards = [self.guide.get(*stage), self._alternative(stage),
                  get_third(*stage) if get_third else None]
        boards = [board for board in boards if board is not None]
        if not isinstance(index, int) or not 0 <= index < len(boards):
            return False
        if already_matches:
            return True
        self.formation = boards[index]
        self.stage = tuple(stage)
        self.using_alternative = index > 0
        self.using_third = index == 2
        self.manual_intervention = False
        self.failure_recovery = False
        self.manual_rebuild = True
        self.pending = None
        self.placed.clear()
        self._placed_forms.clear()
        self.clear_required = True
        self.clear_retries = 0
        self.filter = None
        self.verification_current = False
        self.reason = '依所選攻略重新佈陣'
        return True

    def _record_failed_board(self, stage):
        """Only attribute a loss to the last board the tool actually verified."""
        if self.unattributed_loss and self.last_started_cells is not None:
            self.confirmed_failed_boards.add((tuple(stage), self.last_started_cells))
        self.unattributed_loss = False

    def formation_failed(self, stage, formation):
        return (formation is not None and
                (tuple(stage), frozenset(formation.cells)) in self.confirmed_failed_boards)

    def _count_manual_failure(self, stage):
        if not self._manual_failure_counted:
            self.failures[stage] = self.failures.get(stage, 0) + 1
            self._manual_failure_counted = True

    def _record_manual_progress(self, failed_stage):
        """Resolve a skipped battle label once, without counting the failed stage."""
        if self._manual_progress_stage is not None:
            self._record_progress(self._manual_progress_stage, failed_stage,
                                  first_already_counted=self._manual_previous_win)
            self._manual_progress_stage = None
            self._manual_previous_win = False

    def _observe_failure_recovery(self, obs, now):
        """Try this stage's guide before handing a failed guided attempt to the user."""
        self.verification_current = False
        self.reason = (self.MANUAL_WAIT_REASON if self.manual_intervention
                       else '挑戰失敗，先套用本關攻略')
        current = tuple(obs.stage) if isinstance(obs.stage, (tuple, list)) else None
        confirmed = (current is not None and current == self.confirmed_stage
                     and self._plausible_stage(current))
        if self.manual_intervention and obs.state in ('HOME', 'MAP'):
            self.manual_board_seen = False
            self.manual_unread_battle = False
        if (self.manual_intervention and self.manual_board_seen and obs.state == 'BATTLE'
                and current is None):
            # The battle screen is present, but its stage cannot be read. Do
            # not resume yet; a confirmed victory can complete this attempt.
            self.manual_unread_battle = True
            return None
        if (self.manual_intervention and self.manual_unread_battle
                and self.manual_board_seen and obs.state == 'WIN'):
            self._record_manual_progress(self.manual_stage)
            self._count_manual_failure(self.manual_stage)
            self.manual_intervention = self.failure_recovery = False
            self.manual_board_seen = self.manual_unread_battle = False
            self.battle_stage = self.manual_stage
            self.manual_stage = None
            self.pending = None
            self.started += 1
            self.completed += 1
            self.result_seen = True
            return self._tap(obs, 'continue', '前往下一關')
        # A retry can return to the map rather than directly to preparation.
        # Follow it only while the retry is still pending; after a manual board
        # has been shown, later navigation belongs to the user.
        if (self.manual_intervention and obs.state == 'MAP'
                and self.pending is not None and self.pending.name == 'retry'
                and now-self.pending_at <= 8.):
            return self._tap(obs, 'map_start', '進入主線佈陣')
        if (self.manual_intervention and obs.state == 'MAP'
                and self.pending is not None and self.pending.name == 'map_start'):
            return self._wait_navigation(now)
        if obs.state == 'PREP' and not confirmed and not self.manual_intervention:
            if self.stage_missing_at is None:
                self.stage_missing_at = now
            if now-self.stage_missing_at >= 8.:
                return self._hold('無法確認目前關卡，持續等待')
            return None
        if (self.failure_recovery and obs.state == 'BATTLE'
                and self.pending is not None and self.pending.name == 'retry'):
            # A buffered battle frame can follow the retry touch before the
            # preparation screen appears; it is not a new manual attempt.
            return None
        if (obs.state == 'BATTLE' and confirmed
                and (not self.manual_intervention
                     or (self.manual_board_seen and current == self.manual_stage))):
            self._record_manual_progress(current)
            self._count_manual_failure(current)
            self.failure_recovery = False
            self.manual_intervention = False
            self.manual_stage = None
            self.manual_board_seen = False
            self.manual_unread_battle = False
            self.manual_attempt_stage = current
            self._manual_retry_sent = False
            self._manual_failure_counted = False
            self._manual_progress_stage = None
            self._manual_previous_win = False
            self.pending = None
            self.last_started_cells = None
            self.started += 1
            self.battle_stage = current
            self.result_seen = self.deferred_loss = False
            self.battle_seen = True
            self.reason = '已偵測到手動開戰，繼續自動推關'
            return None
        if obs.state == 'PREP' and confirmed:
            resume_check = self.manual_resume_stage_check
            self.manual_resume_stage_check = False
            if self.manual_intervention and self.manual_stage is not None and current != self.manual_stage:
                previous = self.manual_stage
                next_stage = ((previous[0], previous[1] + 1) if previous[1] < STAGES_PER_CHAPTER
                              else (previous[0] + 1, 1))
                if resume_check and current == next_stage and self.guide.get(*current) is not None:
                    # The user advanced while the tool was paused. The old
                    # manual-wait state belongs to the preceding stage.
                    self._record_progress(previous, current)
                    self.manual_intervention = self.failure_recovery = False
                    self.manual_stage = self.manual_attempt_stage = None
                    self.manual_board_seen = self.manual_unread_battle = False
                    self._manual_progress_stage = None
                    self._manual_previous_win = False
                    self._manual_failure_counted = False
                    self._manual_retry_sent = False
                    self.battle_stage = self.stage = self.formation = None
                    self.battle_seen = self.result_seen = False
                    self.pending = None
                    self.clear_required = True
                    self.reason = '已確認進入下一關，套用攻略'
                    return None
                # Reconcile a result-screen OCR mistake only during the tool's
                # own retry/navigation, never after manual preparation began.
                if (not self.manual_board_seen and self.pending is not None
                        and self.pending.name in ('retry', 'map_start')
                        and now-self.pending_at <= 8.
                        and self.guide.get(*current) is not None
                        and not self._has_attempted_guide(current)
                        and self.manual_attempt_stage != current):
                    self.manual_intervention = False
                    self.failure_recovery = False
                    self.manual_stage = None
                    self.battle_stage = None
                    self.battle_seen = self.result_seen = False
                    self.pending = None
                    return None
                return None
            self.manual_stage = current
            if self.unattributed_loss:
                self._record_failed_board(current)
            self.manual_board_seen = True
            self._record_manual_progress(current)
            self._count_manual_failure(current)
            # Result screens often omit the stage label. Decide only after the
            # preparation screen has independently confirmed the current stage.
            if (not self.manual_intervention and self.alternative_pending_stage is None
                    and self._has_attempted_guide(current)
                    and self.manual_attempt_stage != current
                    and self._next_alternative(current) is not None):
                self.alternative_pending_stage = current
            if not self.manual_intervention and self.alternative_pending_stage == current:
                alternative = self._next_alternative(current)
                if alternative is not None:
                    self.failure_recovery = False
                    self.manual_stage = None
                    self.battle_stage = None
                    self.battle_seen = self.result_seen = False
                    self.pending = None
                    self.stage = current
                    self.formation = alternative
                    self.using_alternative = True
                    self.using_third = alternative is not self._alternative(current)
                    self.alternative_pending_stage = None
                    self.clear_required = True
                    self.reason = '套用第三套攻略' if self.using_third else '套用第二套攻略'
                    return None
            if (not self.manual_intervention and not self._has_attempted_guide(current)
                    and self.manual_attempt_stage != current):
                self.failure_recovery = False
                self.manual_stage = None
                self.battle_stage = None
                self.battle_seen = self.result_seen = False
                self.pending = None
                # Continue through the normal verified guide-placement path.
                return None
            self.failure_recovery = False
            self.manual_intervention = True
            self.reason = self.MANUAL_WAIT_REASON
        if not self.manual_intervention and obs.state in ('MAP', 'HOME'):
            if self.pending is not None:
                if self.pending.name == 'retry' and obs.state == 'MAP':
                    self.pending = None
                else:
                    return self._wait_navigation(now)
            target = 'map_start' if obs.state == 'MAP' else 'home_battle'
            return self._tap(obs, target, '進入主線佈陣')
        if obs.state != 'LOSS':
            self.pending = None
            return None
        # Retry only dismisses the failure and opens preparation. Once sent,
        # repeated frames, pause/resume, and navigation delays cannot resend it.
        if not self._manual_retry_sent:
            point = obs.targets.get('retry')
            if point is not None:
                return FormationAction('retry', point=point,
                                       reason=('挑戰失敗，返回佈陣等待手動調整'
                                               if self.manual_intervention else
                                               '挑戰失敗，返回佈陣套用本關攻略'))
        return None

    def _record_progress(self, previous, current, *, first_already_counted=False):
        cleared = 0
        if current[0] == previous[0] and current[1] > previous[1]:
            cleared = current[1] - previous[1]
        elif current[0] == previous[0] + 1:
            cleared = STAGES_PER_CHAPTER-previous[1]+current[1]
        if first_already_counted:
            cleared = max(0, cleared-1)
        self.completed += cleared

    def _wait_navigation(self, now):
        if now - self.pending_at > 8:
            return self._hold("操作後畫面未切換，持續等待")
        self.reason = "等待操作結果"
        return None

    def _roster_settled(self, obs, now):
        """Card rectangles may stay still while a tab replaces their contents."""
        signature = tuple((card.family, getattr(card, 'element', None),
                           tuple(round(value, 3) for value in card.bounds))
                          for card in obs.roster if getattr(card, 'bounds', None))
        if not self.direct_drag or not signature:
            return True
        if signature != self.scroll_signature:
            self.scroll_signature = signature
            self.scroll_stable_at = now
        return now - self.scroll_stable_at >= .15

    def _rebuild_unconfirmed_placement(self, obs):
        if (not self.direct_drag or self.stage is None
                or obs.state != 'PREP' or obs.stage != self.stage
                or self.confirmed_stage != self.stage or obs.targets.get('clear') is None):
            return self._hold("操作結果無法確認，持續等待")
        stage = tuple(self.stage)
        attempts = self.rebuild_attempts.get(stage, 0)
        if attempts >= 2:
            return self._hold('佈陣驗證連續失敗，持續等待')
        self.rebuild_attempts[stage] = attempts + 1
        self.pending = None
        self.placed.clear()
        self._placed_forms.clear()
        self.placement_retries.clear()
        self.verification_current = False
        self.clear_required = True
        self.clear_retries = 0
        self.filter = None
        self.reset_swipes = self.search_swipes = 0
        return self._tap(obs, 'clear', '落點未確認，重新依攻略佈陣')

    def _acknowledge(self, obs, now):
        action = self.pending
        if action.name == "clear":
            if obs.unit_count == 0:
                self.clear_required = False
                self.clear_retries = 0
                self.placed.clear()
                self._placed_forms.clear()
                self.verification_current = False
                self.placement_retries.clear()
                self.pending = None
                return None
            if (now - self.pending_at >= 1.5 and self.clear_retries < 2
                    and obs.state == 'PREP' and obs.stage == self.stage
                    and self.confirmed_stage == self.stage
                    and obs.unit_count is not None and obs.unit_count > 0
                    and obs.targets.get('clear') is not None):
                # A newly opened preparation screen may ignore the first tap.
                # Reacquire its button and still require an empty-board receipt.
                return self._tap(obs, 'clear', '撤回目前所有塔塔')
        elif action.name in ("place", "stage", "relocate"):
            if obs.unit_count == len(self.placed) + 1:
                # The detector verifies the sprite in the requested grid cell.
                if getattr(obs, "placement", None) == (action.family, *action.cell):
                    if action.name == "stage":
                        row, column = action.destination
                        return FormationAction("relocate",
                                               obs.grid[action.cell[0]][action.cell[1]],
                                               obs.grid[row][column], action.family,
                                               action.destination, "依攻略拖曳塔塔至網格",
                                               form=action.form)
                    self.placed[action.family] = action.cell
                    self._placed_forms[action.family] = action.form
                    self.pending = None
                    self.search_swipes = 0
                    self._complete_verification()
                    return None
                self.reason = "等待確認塔塔落點"
                if now - self.pending_at > 5:
                    return self._rebuild_unconfirmed_placement(obs)
            elif action.name == "relocate" or obs.unit_count != len(self.placed):
                return self._hold("拖曳後的上陣數量不符，持續等待")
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
                                               destination=action.destination,
                                               form=self._card_form(card))
        elif action.name == "auto_toggle":
            if obs.auto_battle is True:
                self.pending = None
                return None
        elif action.name in ('reset_scroll', 'search_scroll'):
            if not self._roster_settled(obs, now):
                if now - self.pending_at > 5:
                    return self._hold("操作結果無法確認，持續等待")
                return None
            self.pending = None
            return None
        elif action.name in ("water", "fire", "grass", "rock", "lightning"):
            selected = getattr(obs, 'selected_element', action.name)
            elements = {card.element for card in obs.roster if getattr(card, 'element', None)}
            content_ready = not hasattr(obs, 'selected_element') or elements == {action.name}
            if selected != action.name or not content_ready:
                if now - self.pending_at >= 1.5 and self.filter_retries < 2:
                    return self._tap(obs, action.name, '篩選攻略所需塔塔')
                if now - self.pending_at > 5:
                    return self._hold("操作結果無法確認，持續等待")
                return None
            if not self._roster_settled(obs, now):
                if now - self.pending_at > 5:
                    return self._hold("操作結果無法確認，持續等待")
                return None
            self.pending = None
            return None
        elif action.name in ("home_battle", "map_start", "retry", "continue", "close"):
            self.pending = None
            return None
        elif action.name == "start":
            return self._wait_navigation(now)
        if now - self.pending_at > 5:
            return self._hold("操作結果無法確認，持續等待")
        return None

    def commit(self, action, now):
        previous = self.pending
        if action.name == 'clear' and self.pending is not None and self.pending.name == 'clear':
            self.clear_retries += 1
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
        if action.name in ('clear', 'place', 'stage', 'relocate'):
            self.verification_current = False
        if action.name in ("water", "fire", "grass", "rock", "lightning"):
            if previous is not None and previous.name == action.name:
                self.filter_retries += 1
            else:
                self.filter_retries = 0
            self.scroll_signature = self.scroll_stable_at = None
            self.filter = action.name
            # Tabs share the roster position. Do not rewind an untouched roster.
            self.reset_swipes = self.roster_right_swipes if self.direct_drag else 2
            self.search_swipes = 0
            self.search_returning_left = False
        elif action.name == "reset_scroll":
            self.reset_swipes = max(0, self.reset_swipes - 1)
            self.roster_right_swipes = max(0, self.roster_right_swipes - 1)
            self.scroll_signature = self.scroll_stable_at = None
        elif action.name == "search_scroll":
            self.search_swipes += 1
            self.roster_right_swipes = min(5, self.roster_right_swipes + 1)
            self.scroll_signature = self.scroll_stable_at = None
        elif action.name == "start":
            self.manual_attempt_stage = None
            if self.verification_current and self.verified_stage == self.stage:
                self.last_started_cells = frozenset(self.formation.cells) if self.formation else None
                if self.using_third:
                    self.third_attempted_stage = tuple(self.stage)
                elif self.using_alternative:
                    self.alternative_attempted_stage = tuple(self.stage)
                else:
                    self.guide_attempted_stage = tuple(self.stage)
            self.started += 1
            self.battle_stage = self.stage
            self.result_seen = self.battle_seen = False
        elif action.name == 'retry' and (self.manual_intervention or self.failure_recovery):
            self._manual_retry_sent = True
