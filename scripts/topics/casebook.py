"""Reusable small experiments. All expected results are authored independently of the code."""
from textwrap import dedent
from scripts.lessons.lab import Example


def experiment(names, parameters, scenarios, questions, setup=""):
    """Compare two or more regimes with the same test and separate interpretations."""
    cases = [v.split("|") for v in scenarios.strip().splitlines()]
    fields = [s.strip() for s in names.split("|")]
    prompts = [v.split("|") for v in questions.strip().splitlines()]
    if len(cases) != len(fields) or not prompts:
        raise ValueError(f"Check scenarios for {names}")
    result = []
    for i, ((values, condition), label) in enumerate(zip(cases, fields)):
        source = (parameters + " = " + values + "\n" + dedent(setup).strip()).strip()
        for entry in prompts:
            title, expression, answers, *notes = entry
            answers = answers.split(";")
            if len(answers) != len(cases) or len(notes) != len(cases):
                raise ValueError(f"Check outputs of {title} in {names}")
            note = f"{condition}。{notes[i]}。"
            result.append(Example(f"{label} · {title}", note, source, expression, answers[i]))
    return tuple(result)


def exercise(setup, rows):
    """Independent tasks with one shared example input; no I/O or evaluation."""
    output = []
    for line in rows.strip().splitlines():
        title, note, expr, expected = line.strip().split("|")
        output.append(Example(title, note + "。", dedent(setup).strip(), expr, expected))
    return tuple(output)
