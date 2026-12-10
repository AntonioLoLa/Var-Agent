from __future__ import annotations

import json
from pathlib import Path

import typer

from var_agent.agent.graph import run_agent
from var_agent.config import get_settings
from var_agent.domain.models import Incident
from var_agent.llm.factory import build_llm_provider
from var_agent.observability import configure_observability
from var_agent.retrieval.retriever import LawRetriever

app = typer.Typer(help="VAR Agent — local-first AI VAR decision system.")


@app.command()
def analyze(
    incident_file: Path = typer.Argument(..., help="Path to a JSON file with a structured Incident")
) -> None:
    """Run the full agent on one incident and print the resulting Decision as JSON."""
    settings = get_settings()
    configure_observability(settings, service_name="var-agent-cli")
    incident = Incident.model_validate_json(incident_file.read_text(encoding="utf-8"))
    retriever = LawRetriever(model_name=settings.embedding_model, top_k=settings.retrieval_top_k)
    llm = build_llm_provider(settings)
    decision = run_agent(incident, retriever, llm, max_revisions=settings.max_revisions)
    typer.echo(json.dumps(decision.model_dump(mode="json"), indent=2))


@app.command()
def eval(
    split: str = typer.Option("test", help="dev, test or all"),
    models: str = typer.Option(
        "", help="Comma-separated Ollama models, or 'fake'. Defaults to the configured model."
    ),
    save: bool = typer.Option(False, help="Write the report to data/eval/results/"),
) -> None:
    """Score the baselines and the agent over data/eval/cases.jsonl."""
    from var_agent.evaluation.run_eval import render_markdown, run_evaluation, save_run

    settings = get_settings()
    configure_observability(settings, service_name="var-agent-eval")
    retriever = LawRetriever(model_name=settings.embedding_model, top_k=settings.retrieval_top_k)
    if not retriever.corpus.official:
        typer.echo("The eval scores the official IFAB corpus: run `make laws` first.", err=True)
        raise typer.Exit(1)
    default_model = "fake" if settings.llm_provider == "fake" else settings.ollama_model
    model_list = [m.strip() for m in models.split(",") if m.strip()] or [default_model]
    run = run_evaluation(
        split=None if split == "all" else split, models=model_list, retriever=retriever
    )
    typer.echo(render_markdown(run))
    if save:
        typer.echo(f"Saved {save_run(run)}")


@app.command()
def laws() -> None:
    """Download the IFAB Laws of the Game PDF and build the official law corpus."""
    from var_agent.retrieval import ifab

    chunks = ifab.build_corpus(ifab.download_pdf())
    typer.echo(f"{len(chunks)} sections of {ifab.EDITION} written to {ifab.CORPUS_PATH}")


@app.command()
def graph() -> None:
    """Print the agent graph as Mermaid. Builds the graph without running it."""
    from var_agent.agent.graph import build_graph
    from var_agent.llm.fake_provider import FakeProvider
    from var_agent.retrieval.embeddings import HashingEmbedder

    compiled = build_graph(LawRetriever(embedder=HashingEmbedder()), FakeProvider())
    typer.echo(compiled.get_graph().draw_mermaid(), nl=False)


@app.command()
def openapi() -> None:
    """Print the API's OpenAPI spec as JSON."""
    from var_agent.api.app import create_app

    typer.echo(json.dumps(create_app().openapi(), indent=2))


@app.command()
def serve(host: str = "0.0.0.0", port: int = 8000, reload: bool = False) -> None:
    """Run the FastAPI app (serves both the API under /api and the static frontend)."""
    import uvicorn

    uvicorn.run("var_agent.api.app:app", host=host, port=port, reload=reload)


if __name__ == "__main__":
    app()
