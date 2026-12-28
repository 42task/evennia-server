"""Check invitations and team boundaries with real Evennia character attributes."""

from unittest.mock import Mock, call, patch

import evennia
from evennia.utils.test_resources import EvenniaCommandTest

from commands.default_cmdsets import CharacterCmdSet
from commands.parties import CmdAnswerParty, CmdFormParty, CmdLeaveParty, CmdParty
from server.conf.cmdparser import cmdparser
from world import parties


class TestParties(EvenniaCommandTest):
    def setUp(self):
        super().setUp()
        self.third = evennia.create_object(self.character_typeclass, key="Char3", location=self.room2)
        sessions = [Mock(get_puppet=Mock(return_value=char))
                    for char in (self.char1, self.char2, self.third)]
        self.enterContext(patch.object(evennia.SESSION_HANDLER, "get_sessions", return_value=sessions))

    def test_live_command_set(self):
        cmdset = CharacterCmdSet()
        for text, expected in (
            ("组队", CmdFormParty), ("邀请 Char2", CmdFormParty), ("接受邀请", CmdAnswerParty),
            ("拒绝邀请", CmdAnswerParty), ("队伍", CmdParty), ("队聊 在哪里", CmdParty),
            ("离队", CmdLeaveParty), ("解散队伍", CmdLeaveParty),
        ):
            with self.subTest(text=text):
                (match,) = cmdparser(text, cmdset, self.char1)
                self.assertEqual(match[0], text.split()[0])
                self.assertIsInstance(match[2], expected)

    def test_invitation_consent_and_private_chat(self):
        self.call(CmdFormParty(), "Char", "不能邀请自己", cmdstring="邀请")
        self.call(CmdFormParty(), "Missing", "未找到", cmdstring="邀请")
        self.assertIsNone(parties.party_id(self.char1))
        self.call(CmdFormParty(), "char3", cmdstring="邀请",
                  msg={self.char1: "已创建队伍", self.third: "Char邀请你加入队伍"})
        self.assertEqual(parties.members(self.char1), [self.char1])
        self.assertFalse(parties.members(self.third))
        self.call(CmdFormParty(), "Char3", "对方有一份", caller=self.char2)
        self.call(CmdAnswerParty(), "", "已拒绝", caller=self.third, cmdstring="拒绝邀请")
        self.call(CmdAnswerParty(), "", "没有有效", caller=self.third)
        self.call(CmdFormParty(), "Char3", "已向Char3发出", cmdstring="邀请")
        self.call(CmdAnswerParty(), "", "Char3加入了队伍", caller=self.third)
        self.assertEqual(parties.members(self.third), [self.char1, self.third])
        self.call(CmdParty(), "", "队长", caller=self.third)
        with patch.object(self.char2, "msg") as outside:
            self.call(CmdParty(), "客栈等我", cmdstring="队聊", caller=self.third,
                      msg={self.char1: "【队伍】Char3：客栈等我", self.third: "【队伍】Char3：客栈等我"})
            outside.assert_not_called()

    def test_expiry_and_full_while_waiting(self):
        with patch("world.parties.monotonic", return_value=0):
            parties.invite(self.char1, self.char2)
        with patch("world.parties.monotonic", return_value=parties.INVITE_SECONDS):
            self.call(CmdAnswerParty(), "", "没有有效", caller=self.char2)
        with self.settings(STORM_LINE_CAPACITY=2):
            parties.invite(self.char1, self.char2)
            parties.invite(self.char1, self.third)
            parties.reply(self.char2, True)
            self.call(CmdAnswerParty(), "", "队伍已满", caller=self.third)
            self.assertIsNone(parties.party_id(self.third))
        self.call(CmdFormParty(), "Char3", "只有队长", caller=self.char2)

    def test_persistent_roster_and_party_limit(self):
        team = [self.char1, self.char2, self.third]
        for name in ("Fourth", "Fifth", "Sixth"):
            team.append(evennia.create_object(self.character_typeclass, key=name, location=self.room2))
        with self.settings(STORM_LINE_CAPACITY=30):
            for target in team[1:5]:
                parties.invite(self.char1, target)
                parties.reply(target, True)
            key = parties.party_id(self.char1)
            for member in team[:5]:
                member.attributes.reset_cache()
                self.assertEqual(parties.party_id(member), key)
                self.assertEqual(parties.members(member), team[:5])
            parties.invite(self.char1, team[5])
            self.call(CmdAnswerParty(), "", "没有有效", caller=team[5])
            self.assertIsNone(parties.party_id(team[5]))

    def test_leadership_and_releasing_empty_party(self):
        parties.invite(self.char2, self.char1)
        parties.reply(self.char1, True)
        key = parties.party_id(self.char2)
        self.assertEqual(parties.members(self.char1), [self.char2, self.char1])
        with patch("world.lines.leave_instance", return_value=True) as move, \
             patch("world.lines.release_party") as release:
            self.call(CmdLeaveParty(), "", "只有队长", cmdstring="解散队伍")
            move.assert_not_called()
            self.call(CmdLeaveParty(), "", "你已离开队伍", caller=self.char2)
            self.assertEqual(parties.members(self.char1), [self.char1])
            self.assertEqual(parties.party_id(self.char1), key)
            self.assertIsNone(parties.party_id(self.char2))
            release.assert_not_called()
            self.call(CmdLeaveParty(), "", "你已离开队伍")
            release.assert_called_once_with(key)
            self.assertEqual(move.call_args_list, [call(self.char2), call(self.char1)])

    def test_disband_failed_exit_and_stale_invite(self):
        parties.invite(self.char1, self.char2)
        parties.reply(self.char2, True)
        parties.invite(self.char1, self.third)
        key = parties.party_id(self.char1)
        with patch("world.lines.leave_instance", return_value=False) as move, \
             patch("world.lines.release_party") as release:
            self.call(CmdLeaveParty(), "", "暂时无法", cmdstring="解散队伍")
            self.assertEqual(parties.members(self.char2), [self.char1, self.char2])
            release.assert_not_called()
            move.return_value = True
            self.call(CmdLeaveParty(), "", "队伍已解散", cmdstring="解散队伍")
            release.assert_called_once_with(key)
            self.assertIsNone(parties.party_id(self.char2))
            self.call(CmdFormParty(), "", "已创建队伍")
            self.assertNotEqual(parties.party_id(self.char1), key)
            self.call(CmdAnswerParty(), "", "没有有效", caller=self.third)
            self.assertIsNone(parties.party_id(self.third))
