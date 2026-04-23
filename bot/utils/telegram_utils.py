import logging
from telegram import PhotoSize

logger = logging.getLogger(__name__)

async def download_photo_bytes(photo_sizes: tuple[PhotoSize,...]) -> bytes:
    if not photo_sizes:
        raise ValueError("No photo sizes provided")
    largest = photo_sizes[-1]
    logger.info(
        f"Downloading photo file_id={largest.file_id} "
        f"dimensions={largest.width}x{largest.height} size={largest.file_size} bytes"
    )
    telegram_file = await largest.get_file()
    image_bytes = await telegram_file.download_as_bytearray()

    return image_bytes
