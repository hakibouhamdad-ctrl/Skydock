import threading
import time

from tests.helpers import wait_until
from skydock.core.engine import Engine
from skydock.core.states import AgentState, TaskStatus
from skydock.core.task_manager import TaskManager


def test_no_runner_fails_honestly(qapp):
    eng = Engine()
    states = []
    eng.state_changed.connect(lambda s, d: states.append((s, d)))
    task = eng.submit("ouvre le bloc-notes")
    assert task.status is TaskStatus.FAILED and "Aucun modèle" in task.errors[0]
    assert eng.state is AgentState.ERROR and states[-1][0] == "error"
    assert not task.verified                         # jamais de succès sans vérification


def test_empty_instruction_ignored(qapp):
    assert Engine().submit("   ") is None


def test_success_flow(qapp):
    eng = Engine()
    eng.set_runner(lambda ctx: (ctx.log_action("étape 1"), "fini")[1], "test")
    task = eng.submit("tâche")
    assert wait_until(qapp, lambda: eng.state is AgentState.SUCCESS)
    saved = eng.tasks.get(task.id)
    assert saved.status is TaskStatus.DONE and saved.result == "fini" and saved.actions == ["étape 1"]


def test_pause_blocks_and_resume_continues(qapp):
    eng = Engine()
    progress = []
    def runner(ctx):
        for i in range(50):
            ctx.checkpoint(); progress.append(i); time.sleep(0.02)
        return "ok"
    eng.set_runner(runner)
    eng.submit("long")
    assert wait_until(qapp, lambda: len(progress) >= 3)
    assert eng.pause() and eng.state is AgentState.PAUSED
    time.sleep(0.15); frozen = len(progress); time.sleep(0.3)
    assert len(progress) <= frozen + 1               # réellement bloqué pendant la pause
    assert eng.resume()
    assert wait_until(qapp, lambda: eng.state is AgentState.SUCCESS, 10)
    assert len(progress) == 50


def test_stop_cancels_even_while_paused(qapp):
    eng = Engine()
    def runner(ctx):
        while True:
            ctx.checkpoint(); time.sleep(0.01)
    eng.set_runner(runner)
    task = eng.submit("infini")
    wait_until(qapp, lambda: eng.busy)
    eng.pause(); assert eng.stop()
    assert wait_until(qapp, lambda: not eng.busy)
    assert eng.tasks.get(task.id).status is TaskStatus.CANCELLED
    assert eng.state is AgentState.IDLE


def test_runner_exception_becomes_error_not_crash(qapp):
    eng = Engine()
    def runner(ctx):
        raise RuntimeError("boum")
    eng.set_runner(runner)
    task = eng.submit("x")
    assert wait_until(qapp, lambda: eng.state is AgentState.ERROR)
    t = eng.tasks.get(task.id)
    assert t.status is TaskStatus.FAILED and "boum" in t.errors[0]


def test_second_task_rejected_while_busy(qapp):
    eng = Engine(); gate = threading.Event()
    eng.set_runner(lambda ctx: (gate.wait(5), "ok")[1])
    assert eng.submit("a") is not None
    assert eng.submit("b") is None
    gate.set(); wait_until(qapp, lambda: not eng.busy)


def test_shutdown_stops_running_task(qapp):
    eng = Engine()
    def runner(ctx):
        while True:
            ctx.checkpoint(); time.sleep(0.01)
    eng.set_runner(runner); eng.submit("x"); wait_until(qapp, lambda: eng.busy)
    eng.shutdown()
    assert not eng.busy


def test_interrupted_tasks_marked_on_restart(tmp_path):
    db = tmp_path / "t.db"
    tm = TaskManager(db); t = tm.create("x"); t.status = TaskStatus.RUNNING; tm.update(t); tm.close()
    tm2 = TaskManager(db)
    got = tm2.get(t.id)
    assert got.status is TaskStatus.CANCELLED and got.errors and got.finished_at


def test_clear_history_keeps_active(tmp_path):
    tm = TaskManager(tmp_path / "t.db")
    a = tm.create("a"); a.status = TaskStatus.DONE; tm.update(a)
    b = tm.create("b"); b.status = TaskStatus.RUNNING; tm.update(b)
    assert tm.clear_history() == 1
    assert [t.id for t in tm.list()] == [b.id]
