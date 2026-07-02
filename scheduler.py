import asyncio
import sys
import logging
from datetime import datetime
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s'
)
logger = logging.getLogger(__name__)

async def run_pipeline_job():
    """Main job that runs the full PostPilot pipeline"""
    try:
        logger.info("🤖 PostPilot pipeline starting...")
        from tools.discord_notifier import send_pipeline_start
        await send_pipeline_start()

        from pipeline.graph import run_pipeline
        result = await run_pipeline()

        if result and result.get("error"):
            logger.error(f"Pipeline finished with error: {result['error']}")
            from tools.discord_notifier import send_pipeline_error
            await send_pipeline_error(result["error"])
        else:
            logger.info("✅ Pipeline completed successfully")
            
        return result

    except Exception as e:
        logger.error(f"❌ Pipeline failed: {e}")
        try:
            from tools.discord_notifier import send_pipeline_error
            await send_pipeline_error(str(e))
        except:
            pass
        raise

async def main():
    is_test = "--test" in sys.argv

    # Import Discord bot
    from tools.discord_bot import bot, DISCORD_BOT_TOKEN

    if is_test:
        # In test mode: start bot then run pipeline once
        async def run_test():
            await asyncio.sleep(3)  # Wait for bot to connect
            await run_pipeline_job()
            logger.info("🧪 TEST MODE complete")

        # Run bot and test pipeline concurrently
        await asyncio.gather(
            bot.start(DISCORD_BOT_TOKEN),
            run_test()
        )
        return

    # Production mode: run bot + daily scheduler together
    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        run_pipeline_job,
        trigger='cron',
        hour=9,
        minute=0,
        id='daily_post',
        replace_existing=True
    )
    scheduler.start()
    logger.info("🚀 PostPilot Scheduler + Discord Bot started")

    # Run both bot and scheduler concurrently
    await asyncio.gather(
        bot.start(DISCORD_BOT_TOKEN),
        keep_alive()
    )

async def keep_alive():
    """Keep scheduler running"""
    while True:
        await asyncio.sleep(60)

if __name__ == "__main__":
    # This is the correct way to run async code as entry point
    asyncio.run(main())
