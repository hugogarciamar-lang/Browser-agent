"""B1: two callers, one reader, answers in the wrong order. No Chrome needed.

python -m experiments.futures
"""
import asyncio

pending: dict[int, asyncio.Future] = {}


async def caller(number: int) -> None:
    pending[number] = asyncio.get_running_loop().create_future()
    print(f"caller {number}: asked, now waiting")
    answer = await pending[number]
    print(f"caller {number}: got {answer!r}")


async def reader() -> None:
    for number in (2, 1):  # answer 2 comes back before answer 1
        await asyncio.sleep(1)
        print(f"reader: answer {number} arrived")
        pending.pop(number).set_result(f"answer {number}")


async def main() -> None:
    reader_task = asyncio.create_task(reader())
    await asyncio.gather(caller(1), caller(2))
    await reader_task


asyncio.run(main())
