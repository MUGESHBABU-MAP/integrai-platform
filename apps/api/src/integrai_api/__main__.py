"""Run the API with the application's structured logging configuration."""

import uvicorn

from integrai_api.app import create_app
from integrai_api.core.config import get_settings


def main() -> None:
    """Start the Uvicorn server using settings from the environment."""

    settings = get_settings()
    application = create_app(settings)
    uvicorn.run(
        application,
        host=settings.host,
        port=settings.port,
        log_config=None,
        access_log=False,
        server_header=False,
    )


if __name__ == "__main__":
    main()
