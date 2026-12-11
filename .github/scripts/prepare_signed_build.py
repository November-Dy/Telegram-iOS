#!/usr/bin/env python3
"""Prepare this repository's configuration and Match data for GitHub Actions."""

import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPOSITORY_ROOT / "build-system" / "Make"))

from BuildConfiguration import load_codesigning_data_from_git


def parse_arguments():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--codesigning-type",
        required=True,
        choices=["development", "adhoc", "appstore", "enterprise"],
    )
    parser.add_argument("--configuration-output", required=True, type=Path)
    parser.add_argument("--codesigning-output", required=True, type=Path)
    parser.add_argument("--work-directory", required=True, type=Path)
    return parser.parse_args()


def write_configuration(arguments):
    is_appstore = arguments.codesigning_type == "appstore"
    configuration = {
        "bundle_id": os.environ["TELEGRAM_BUNDLE_ID"],
        "api_id": os.environ["TELEGRAM_API_ID"],
        "api_hash": os.environ["TELEGRAM_API_HASH"],
        "team_id": os.environ["TELEGRAM_TEAM_ID"],
        "is_internal_build": "false" if is_appstore else "true",
        "is_appstore_build": "true" if is_appstore else "false",
        "appstore_id": os.environ.get("TELEGRAM_APPSTORE_ID") or "0",
        "app_specific_url_scheme": "tg",
        "premium_iap_product_id": "",
        "enable_siri": False,
        "enable_icloud": False,
    }
    arguments.configuration_output.parent.mkdir(parents=True, exist_ok=True)
    arguments.configuration_output.write_text(
        json.dumps(configuration, indent=2) + "\n", encoding="utf-8"
    )


def prepare_codesigning(arguments):
    private_key = os.environ.get("CODESIGNING_PRIVATE_KEY")
    temporary_key_path = None
    try:
        if private_key:
            with tempfile.NamedTemporaryFile(mode="w", delete=False) as key_file:
                key_file.write(private_key)
                if not private_key.endswith("\n"):
                    key_file.write("\n")
                temporary_key_path = key_file.name
            os.chmod(temporary_key_path, 0o600)

        load_codesigning_data_from_git(
            working_dir=str(arguments.work_directory),
            repo_url=os.environ["CODESIGNING_REPOSITORY"],
            temp_key_path=temporary_key_path,
            branch=os.environ["TELEGRAM_TEAM_ID"],
            password=os.environ["TELEGRAM_CODESIGNING_GIT_PASSWORD"],
            always_fetch=True,
        )
    finally:
        if temporary_key_path:
            Path(temporary_key_path).unlink(missing_ok=True)

    decrypted_directory = arguments.work_directory / "decrypted"
    profile_directory = decrypted_directory / "profiles" / arguments.codesigning_type
    certificate_type = {
        "development": "development",
        "enterprise": "enterprise",
        "adhoc": "distribution",
        "appstore": "distribution",
    }[arguments.codesigning_type]
    certificate_directory = decrypted_directory / "certs" / certificate_type

    for source_directory in (profile_directory, certificate_directory):
        if not source_directory.is_dir():
            raise FileNotFoundError(
                f"Required codesigning directory does not exist: {source_directory}"
            )

    shutil.copytree(
        profile_directory,
        arguments.codesigning_output / "profiles",
        dirs_exist_ok=True,
    )
    shutil.copytree(
        certificate_directory,
        arguments.codesigning_output / "certs",
        dirs_exist_ok=True,
    )


def main():
    arguments = parse_arguments()
    write_configuration(arguments)
    prepare_codesigning(arguments)


if __name__ == "__main__":
    main()
