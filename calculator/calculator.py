"""
A cloned and improved version of paddo's calculator cog.
"""

import asyncio
import discord
import re
import sys
import textwrap
from io import BytesIO
from functools import reduce
from redbot.core import Config, checks, commands
from redbot.core.utils.chat_formatting import box, inline, humanize_number
from tsutils.helper_functions import timeout_after

ANS_HISTORY_LIMIT = 5


def _ans_numeric_slots(limit=ANS_HISTORY_LIMIT):
    """Return ans1..ansL, longest first so alternations prefer ans10 over ans1."""
    return sorted(('ans{}'.format(rank) for rank in range(1, limit + 1)), key=len, reverse=True)


def _ans_s_alias_pattern(limit=ANS_HISTORY_LIMIT):
    """Regex for ans plus 1..L-1 extra s characters (s count + 1 is the rank). Never matches for L=1."""
    if limit <= 1:
        return r'(?!)'
    return r'\bans(s{1,%d})\b' % (limit - 1)


def _ans_command_aliases(limit=ANS_HISTORY_LIMIT):
    """Aliases: ans1..ansL plus ans followed by s*(rank-1) for ranks 2..L."""
    aliases = ['ans{}'.format(rank) for rank in range(1, limit + 1)]
    aliases.extend('ans' + 's' * (rank - 1) for rank in range(2, limit + 1))
    return aliases


def _ans_help_text(limit=ANS_HISTORY_LIMIT):
    """Compose help text that describes exactly the slots the history limit provides."""
    if limit <= 1:
        saved = "Your last answer in a channel is saved as ans or ans1."
    else:
        examples = ", ".join(
            "{} = ans{}".format("ans" + "s" * (rank - 1), rank)
            for rank in range(2, min(limit, 4) + 1)
        )
        if limit > 3:
            examples += ", ..."
        if limit == 2:
            slots = "ans or ans1 is the most recent, then ans2 is older"
        else:
            slots = ("ans or ans1 is the most recent, then ans2 through ans{} are older"
                     .format(limit))
        saved = ("Your last {} answers in a channel are saved: {}; extra trailing s "
                 "characters also work ({}).".format(limit, slots, examples))
    body = ("This calculator works by first validating the content of your query against a "
            "whitelist, and then executing a python eval() on it, so some common syntax wont "
            "work.  " + saved)
    return "\n" + textwrap.fill(body, width=100) + "\nHere is the full symbol whitelist:\n"


ANS_SLOT_TOKENS = '|'.join([*_ans_numeric_slots(), 'ans'])

ACCEPTED_TOKENS = (r'[\[\]\-()*+/0-9=.,% |&<>~_^]|>=|<=|==|!=|factorial|randrange|isfinite|copysign'
                   r'|radians|isclose|degrees|randint|lgamma|choice|random|round|log1p|log10|ldexp'
                   r'|isnan|isinf|hypot|gamma|frexp|floor|expm1|atanh|atan2|asinh|acosh|False|range'
                   r'|tanh|sqrt|sinh|modf|log2|fmod|fabs|erfc|cosh|ceil|atan|asin|acos|else|True'
                   r'|fsum|tan|sin|pow|nan|log|inf|gcd|sum|exp|erf|cos|for|not|abs|and|'
                   + ANS_SLOT_TOKENS
                   + r'|pi|in|is|or|if|e|j|x')

ALTERED_TOKENS = {'^': '**', '_': 'ans'}

ANS_COMMAND_ALIASES = _ans_command_aliases()
_ANS_S_ALIAS_RE = re.compile(_ans_s_alias_pattern())
_ANS_REFERENCE_RE = re.compile(r'\bans([0-9]+)?\b')

HELP_MSG = _ans_help_text()


def _ans_history(stored):
    """Normalize a stored per-channel value to a newest-first list of result strings."""
    if isinstance(stored, list):
        return [value for value in stored if isinstance(value, str)][:ANS_HISTORY_LIMIT]
    if isinstance(stored, str):
        return [stored]
    return []


def _expand_ans_aliases(inp):
    """Expand trailing-s aliases like anss into ans2 (s count + 1)."""
    return _ANS_S_ALIAS_RE.sub(lambda m: 'ans{}'.format(len(m.group(1)) + 1), inp)


def _ans_references(inp):
    """Return the set of ans slot numbers (1 = most recent) referenced in the input."""
    return {int(index) if index else 1 for index in _ANS_REFERENCE_RE.findall(inp)}


def _validate_saved_value(value):
    """Check a stored result the same way the cog always has before interpolating it."""
    if re.sub(ACCEPTED_TOKENS, '', value):
        return False
    try:
        timeout_after(.2)(eval)(value)
    except Exception:
        return False
    return True


class Calculator(commands.Cog):
    """Calculate expressions via python exec, but safely so users can do it too!"""
    def __init__(self, bot, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.bot = bot
        self.config = Config.get_conf(self, identifier=857907)
        self.config.register_user(ans={})

        """
        CONFIG: Config
        |   USERS: Config
        |   |   ans: channel_id -> list[str]  (newest first, at most ANS_HISTORY_LIMIT)
        """

    async def red_get_data_for_user(self, *, user_id):
        """Get a user's personal data."""
        udata = await self.config.user_from_id(user_id).ans()

        data = "You have previous answers stored in {} channels.\n".format(len(udata))

        if not udata:
            data = "No data is stored for user with ID {}.\n".format(user_id)

        return {"user_data.txt": BytesIO(data.encode())}

    async def red_delete_data_for_user(self, *, requester, user_id):
        """Delete a user's personal data."""
        await self.config.user_from_id(user_id).clear()

    @commands.command()
    async def helpcalc(self, ctx):
        """Whispers info on how to use the calculator."""
        help_msg = HELP_MSG + '\n' + ACCEPTED_TOKENS
        try:
            await ctx.author.send(box(help_msg))
        except discord.Forbidden:
            await ctx.send("Failed to send to user.  I might be blocked.")

    @commands.command(aliases=['calc', 'math'])
    @checks.bot_has_permissions(embed_links=True)
    async def calculator(self, ctx, *, inp):
        """Evaluate equations. Use helpcalc for more info."""
        inp = _expand_ans_aliases(inp.lower())
        unaccepted = re.sub(ACCEPTED_TOKENS, '', inp)
        for token in ALTERED_TOKENS:
            inp = inp.replace(token, ALTERED_TOKENS[token])
        inp = re.sub(r'(?<=\d),(?=\d)', '', inp)

        if unaccepted:
            err_msg = 'Found unexpected symbols inside the input: {}'.format(", ".join(unaccepted))
            help_msg = 'Use {0.prefix}helpcalc for info on how to use this command'
            await ctx.send(inline(err_msg + '\n' + help_msg.format(ctx)))
            return

        stored = (await self.config.user(ctx.author).ans()).get(str(ctx.channel.id))
        history = _ans_history(stored)
        ans_refs = _ans_references(inp)

        if ans_refs and not history:
            await ctx.send("You don't have a previous result saved.")
            return

        if ans_refs and max(ans_refs) > len(history):
            count = len(history)
            await ctx.send("You only have {} previous result{} saved.".format(
                count, "" if count == 1 else "s"))
            return

        assignments = []
        for index, value in enumerate(history, start=1):
            if not _validate_saved_value(value):
                if index in ans_refs:
                    await ctx.send(f"The previous saved result ({value}) was invalid.")
                    return
                value = "None"
            if index == 1:
                assignments.append(f"ans = ans1 = {value}")
            else:
                assignments.append(f"ans{index} = {value}")

        statements = ['from math import *', 'from random import *', *assignments,
                      f"print(eval('{inp}'), end='', flush=True)"]
        cmd = '''{} -c "{}"'''.format(sys.executable, ';'.join(statements))

        try:
            proc = await asyncio.create_subprocess_shell(
                cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=2)
            if stderr:
                await ctx.send(inline(stderr.decode("utf-8").strip().split('\n')[-1]))
                return
            calc_result = stdout.decode('utf-8').strip()
        except asyncio.TimeoutError:
            await ctx.send(inline('Command took too long to execute. Quit trying to break the bot.'))
            return

        if len(calc_result) > 1024:
            await ctx.send(inline("The result is obnoxiously long!  Try a request under 1k characters!"))
        elif len(calc_result) > 0:
            if re.fullmatch(r'0\.\d+', calc_result):
                calc_result = str(round(float(calc_result), 3))

            em = discord.Embed(color=discord.Color.greyple())
            em.add_field(name='Input', value='`{}`'.format(inp))
            em.add_field(name='Result', value=calc_result)
            if re.fullmatch(r'-?\d{5,}\.?\d*', calc_result):
                em.add_field(name='Result (Fancy)', value=humanize_number(float(calc_result)), inline=False)
            async with self.config.user(ctx.author).ans() as ans:
                channel_id = str(ctx.channel.id)
                history = _ans_history(ans.get(channel_id))
                history.insert(0, calc_result)
                ans[channel_id] = history[:ANS_HISTORY_LIMIT]
            await ctx.send(embed=em)

    @commands.command(name='ans', aliases=ANS_COMMAND_ALIASES)
    async def ans(self, ctx):
        """Recall a saved answer; ans/ans1 is the most recent. Extra s aliases work (e.g. anss = ans2)."""
        invoked = _expand_ans_aliases(ctx.invoked_with.lower())
        refs = _ans_references(invoked)
        rank = min(refs) if refs else 1

        stored = (await self.config.user(ctx.author).ans()).get(str(ctx.channel.id))
        history = _ans_history(stored)

        if not history:
            await ctx.send("You don't have a previous result saved.")
            return

        if rank > len(history):
            count = len(history)
            await ctx.send("You only have {} previous result{} saved.".format(
                count, "" if count == 1 else "s"))
            return

        await ctx.send(history[rank - 1])

    @commands.command()
    @checks.bot_has_permissions(embed_links=True)
    async def add(self, ctx, *inp: int):
        """Adds a string of numbers"""
        if not inp:
            await ctx.send_help()
            return
        em = discord.Embed(color=discord.Color.greyple())
        em.add_field(name='Input', value='`{}`'.format('+'.join(map(str, inp))))
        em.add_field(name='Result', value=str(sum(inp)))
        if abs(sum(inp)) >= 1e5:
            em.add_field(name='Result (Fancy)', value=humanize_number(sum(inp)))
        await ctx.send(embed=em)

    @commands.command()
    @checks.bot_has_permissions(embed_links=True)
    async def multiply(self, ctx, *inp: int):
        """Multiplies a string of numbers"""
        if not inp:
            await ctx.send_help()
            return
        em = discord.Embed(color=discord.Color.greyple())
        result = reduce(lambda x, y: x * y, inp, 1)
        em.add_field(name='Input', value='`{}`'.format('*'.join(map(str, inp))))
        em.add_field(name='Result', value=str(result))
        if abs(result) >= 1e5:
            em.add_field(name='Result (Fancy)', value=humanize_number(result))
        await ctx.send(embed=em)
