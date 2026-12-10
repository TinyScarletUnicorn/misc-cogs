from .calculator import Calculator

__red_end_user_data_statement__ = "The five most recent answers in each channel are stored."


async def setup(bot):
    await bot.add_cog(Calculator(bot))
