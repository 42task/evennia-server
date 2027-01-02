"""
Command sets

All commands in the game must be grouped in a cmdset.  A given command
can be part of any number of cmdsets and cmdsets can be added/removed
and merged onto entities at runtime.

To create new commands to populate the cmdset, see
`commands/command.py`.

This module wraps the default command sets of Evennia; overloads them
to add/remove commands from the default lineup. You can create your
own cmdsets by inheriting from them or directly from `evennia.CmdSet`.

"""

from evennia import default_cmds
from commands import chinese
from commands.innkeeper import CmdInnkeeper
from commands.tide import CmdTide
from commands.lines import CmdLines
from commands.parties import PARTY_COMMANDS
from commands.social import CmdChannel, CmdPage
from commands.login import CmdCharCreate, CmdCharDelete
from commands.preferences import CmdAccess, CmdColor, CmdOption, CmdStyle


class CharacterCmdSet(default_cmds.CharacterCmdSet):
    """
    The `CharacterCmdSet` contains general in-game commands like `look`,
    `get`, etc available on in-game Character objects. It is merged with
    the `AccountCmdSet` when an Account puppets a Character.
    """

    key = "DefaultCharacter"

    def at_cmdset_creation(self):
        """
        Populates the cmdset
        """
        super().at_cmdset_creation()
        self.add(CmdInnkeeper())
        self.add(CmdTide())
        for cmd in (
            CmdLines, *PARTY_COMMANDS,
            chinese.CmdGuide, chinese.CmdBuilderDocs, chinese.CmdUnknown, chinese.CmdStatus, chinese.CmdOutfit,
            chinese.CmdInventory, chinese.CmdPickUp, chinese.CmdDrop, chinese.CmdPose,
            chinese.CmdTime, chinese.CmdAbout, chinese.CmdNick, CmdAccess,
        ):
            self.add(cmd())


class AccountCmdSet(default_cmds.AccountCmdSet):
    """
    This is the cmdset available to the Account at all times. It is
    combined with the `CharacterCmdSet` when the Account puppets a
    Character. It holds game-account-specific commands, channel
    commands, etc.
    """

    key = "DefaultAccount"

    def at_cmdset_creation(self):
        """
        Populates the cmdset
        """
        super().at_cmdset_creation()
        self.add(chinese.CmdWho())
        self.add(CmdChannel())
        self.add(CmdPage())
        self.add(CmdCharCreate())
        self.add(CmdCharDelete())
        self.add(chinese.CmdNick())
        self.add(CmdColor())
        self.add(CmdOption())
        self.add(CmdStyle())
        self.add(chinese.CmdGuide())
        self.add(chinese.CmdUnknown())


class UnloggedinCmdSet(default_cmds.UnloggedinCmdSet):
    """
    Command set available to the Session before being logged in.  This
    holds commands like creating a new account, logging in, etc.
    """

    key = "DefaultUnloggedin"

    def at_cmdset_creation(self):
        """
        Populates the cmdset
        """
        super().at_cmdset_creation()
        from commands.login import CmdConnect, CmdLoginHelp, CmdRegister, CmdDisconnect

        self.add(CmdConnect())
        self.add(CmdLoginHelp())
        self.add(CmdRegister())
        self.add(CmdDisconnect())
        self.add(chinese.CmdUnknown())


class SessionCmdSet(default_cmds.SessionCmdSet):
    """
    This cmdset is made available on Session level once logged in. It
    is empty by default.
    """

    key = "DefaultSession"

    def at_cmdset_creation(self):
        """
        This is the only method defined in a cmdset, called during
        its creation. It should populate the set with command instances.

        As and example we just add the empty base `Command` object.
        It prints some info.
        """
        super().at_cmdset_creation()
        #
        # any commands you add below will overload the default ones.
        #
