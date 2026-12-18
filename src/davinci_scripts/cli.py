"""Command line entry point: `davinci-scripts beats PATH`"""

import json
from pathlib import Path

import click

from davinci_scripts import install as installer
from davinci_scripts.beats import cache
from davinci_scripts.beats.analysis import analyze_file
from davinci_scripts.beats.audio import AudioError
from davinci_scripts.beats.detect import Detector
from davinci_scripts.helper.serve import ROOT, serve


@click.group()
def main():
    """Scripts for DaVinci Resolve"""


@main.command()
@click.argument("path", type=click.Path(path_type=Path))
@click.option(
    "--no-cache", is_flag=True, help="Analyse again, ignoring any cached result."
)
def beats(path: Path, no_cache: bool):
    """Print the beat, bar, half-phrase and phrase times of a media file as JSON."""
    try:
        analysis = _analysis(path, use_cache=not no_cache)
    except (AudioError, cache.CacheError) as error:
        click.echo(str(error), err=True)
        raise SystemExit(2) from error
    click.echo(json.dumps(analysis))


def _analysis(path: Path, use_cache: bool) -> dict:
    key = cache.key(path)
    if use_cache:
        cached = cache.load(key)
        if cached is not None:
            return cached
    analysis = analyze_file(path, Detector())
    cache.store(key, analysis)
    return analysis


@main.command(name="install")
def install_command():
    """Set up the shared folder and the helper, and open Finder for the Lua script"""
    repo = Path(__file__).resolve().parents[2]
    click.echo("\n".join(installer.install(repo)))


@main.command(name="serve")
def serve_command():
    """Analyse the requests in the shared folder, then exit"""
    handled = serve(ROOT, lambda path: _analysis(path, use_cache=True))
    click.echo(f"handled {handled} request(s)")
