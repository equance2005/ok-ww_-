from qfluentwidgets import FluentIcon

from ok import Logger
from src.task.BaseCombatTask import BaseCombatTask, CharRevivedException
from src.task.WWOneTimeTask import WWOneTimeTask

logger = Logger.get_logger(__name__)


class TacetTask(WWOneTimeTask, BaseCombatTask):

    # 凝素领域名称列表 (与 F2 列表中从上到下的顺序一致)
    TACET_NAMES = [
        "1", "2", "3", "4", "5", "6", "7", "8", "9",
        "10", "11", "12", "13", "14", "15", "16", "17",
    ]

    # 无音区图标路径 (与 TACET_NAMES 一一对应)
    _ICON_DIR = "assets/Silence_Zone_images"
    TACET_ICONS = [
        f"{_ICON_DIR}/Silence_1.png",
        f"{_ICON_DIR}/Silence_2.png",
        f"{_ICON_DIR}/silence_3.png",
        f"{_ICON_DIR}/Silence_4.png",
        f"{_ICON_DIR}/silence_5.png",
        f"{_ICON_DIR}/silence_6.png",
        f"{_ICON_DIR}/silence_7.png",
        f"{_ICON_DIR}/silence_8.png",
        f"{_ICON_DIR}/silence_9.png",
        f"{_ICON_DIR}/silence_10.png",
        f"{_ICON_DIR}/silence_11.png",
        f"{_ICON_DIR}/silence_12.png",
        f"{_ICON_DIR}/silence_13.png",
        f"{_ICON_DIR}/silence_14.png",
        f"{_ICON_DIR}/silence_15.png",
        f"{_ICON_DIR}/silence_16.png",
        f"{_ICON_DIR}/silence_17.png",
    ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.icon = FluentIcon.FLAG
        self.group_name = "Dungeon"
        self.group_icon = FluentIcon.HOME
        self.description = "Farms the selected Tacet Suppression, until no stamina. Must be able to teleport (F2)."
        self.name = "Tacet Suppression"
        self.support_schedule_task = True
        default_config = {
            'Which Tacet Suppression to Farm': self.TACET_NAMES[0],
        }
        self.total_number = 17
        self.target_enemy_time_out = 10
        default_config.update(self.default_config)
        self.config_description = {
            'Which Tacet Suppression to Farm': 'The Tacet Suppression number in the F2 list.',
        }
        self.config_type['Which Tacet Suppression to Farm'] = {
            'type': 'drop_down',
            'options': self.TACET_NAMES,
            'option_icons': self.TACET_ICONS,
            'icon_size': 108,
        }
        self.default_config = default_config
        self.door_walk_method = {  # starts with 0
            0: [],
            1: [],
            2: [],
            3: [],
            4: [],
            5: [],
            6: [],
            7: [["a", 0.3]],
            8: [["d", 0.6]],
            9: [["a", 1.5], ["w", 3], ["a", 2.5]],
        }
        self.stamina_once = 60

    def run(self):
        super().run()
        self.ensure_main(time_out=180)
        self.wait_in_team_and_world(esc=True)
        self.farm_tacet()

    def farm_tacet(self, daily=False, used_stamina=0, config=None):
        if config is None:
            config = self.config
        if daily:
            must_use = 180 - used_stamina
        else:
            must_use = 0
        self.info_incr('used stamina', 0)
        fail_count = 0
        while True:
            self.sleep(1)
            self.openF2Book("gray_book_boss")
            current, back_up, total = self.get_stamina()
            if current == -1:
                self.click_relative(0.04, 0.4, after_sleep=1)
                current, back_up, total = self.get_stamina()
            if total < self.stamina_once:
                return self.not_enough_stamina()

            self.open_boss_book('wuyin')
            # 将名称/字符串选项转换为 0-based 索引
            selected = config.get('Which Tacet Suppression to Farm', self.TACET_NAMES[0])
            if isinstance(selected, int):
                index = selected - 1
            else:
                # 字符串匹配: "凝素领域 1" → index 0
                try:
                    index = self.TACET_NAMES.index(selected)
                except ValueError:
                    # 兼容旧纯数字配置
                    import re
                    match = re.search(r'(\d+)', str(selected))
                    index = int(match.group(1)) - 1 if match else 0
            self.teleport_to_tacet(index)
            self.wait_click_travel()
            self.wait_in_team_and_world(time_out=120)
            self.sleep(2)
            if self.door_walk_method.get(index) is not None:
                for method in self.door_walk_method.get(index):
                    self.send_key_down(method[0])
                    self.sleep(method[1])
                    self.send_key_up(method[0])
                    self.sleep(0.05)
                reached_tacet = self.run_until(lambda: self.in_combat() or self.find_treasure_icon(), 'w',
                                               time_out=5, running=True, target=False, post_walk=1)

                if not reached_tacet:
                    reached_tacet = self.run_until(lambda: self.in_combat() or self.find_treasure_icon(), 'w',
                                                   time_out=5, running=True, target=True, post_walk=1)
                    if not reached_tacet:
                        raise Exception('Tacet can not walk to combat')
                treasure_ready = not self.in_combat() and self.find_treasure_icon()
            else:
                self.walk_until_f(time_out=4, backward_time=0, raise_if_not_found=True)
                self.pick_f(handle_claim=False)
                treasure_ready = False
            try:
                if treasure_ready:
                    self.log_info('farm_tacet: treasure already found, skip combat')
                else:
                    self.combat_once()
                    self.sleep(3)
                self.walk_to_treasure()
                self.pick_f(handle_claim=False)
            except CharRevivedException:
                self.log_info('farm_tacet: death recovered, re-enter from F2 book')
                continue
            except Exception as e:
                fail_count += 1
                self.log_error(f'farm_tacet: Exception, retry fail_count:{fail_count}', e)
                if fail_count <= 3:
                    continue
                else:
                    raise e
            can_continue, used = self.use_stamina(once=self.stamina_once, must_use=must_use)
            self.info_incr('used stamina', used)
            self.sleep(4)
            self.click(0.51, 0.84, after_sleep=3)
            if not can_continue:
                return self.not_enough_stamina()
            must_use -= used

    def not_enough_stamina(self, back=True):
        self.log_info(f"used all stamina")
        if back:
            self.back(after_sleep=1)

    def teleport_to_tacet(self, index):
        self.info_set('Teleport to Tacet Suppression', index)
        if index >= self.total_number:
            raise IndexError(f'Index out of range, max is {self.total_number}')
        self.click_on_book_target(index + 1, self.total_number)
