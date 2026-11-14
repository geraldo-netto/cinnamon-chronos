const assert = require("node:assert/strict");
const { test } = require("node:test");
const { VisibleRefresh } = require("../files/chronos@geraldo-netto/6.0/visibleRefresh");

function refreshFixture(callback = () => {}, onAdmission = () => {}) {
    const timers = new Map();
    const cancelled = [];
    let serial = 0;
    const controller = new VisibleRefresh({
        callback,
        schedule(delay, tick) {
            assert.equal(delay, 1000);
            const id = ++serial;
            timers.set(id, tick);
            onAdmission(tick);
            return id;
        },
        cancel(id) {
            assert.equal(timers.delete(id), true, "cancel exactly the live source");
            cancelled.push(id);
        }
    });
    return { controller, timers, cancelled };
}

function soleTick(timers) {
    assert.equal(timers.size, 1);
    return [...timers.values()][0];
}

test("T1234: hidden refresh owns no timer; visible refresh owns exactly one", () => {
    let updates = 0;
    const { controller, timers, cancelled } = refreshFixture(() => updates++);
    controller.setVisible(false);
    assert.equal(timers.size, 0);
    controller.setVisible(true);
    controller.setVisible(true);
    const tick = soleTick(timers);
    assert.equal(tick(), true);
    assert.equal(tick(), true);
    assert.equal(updates, 2);
    controller.setVisible(false);
    controller.setVisible(false);
    assert.deepEqual(cancelled, [1]);
    assert.equal(tick(), false);
    assert.equal(updates, 2);
    controller.setVisible(true);
    assert.notEqual(soleTick(timers), tick);
    controller.destroy();
    controller.destroy();
    controller.setVisible(true);
    assert.equal(timers.size, 0);
    assert.deepEqual(cancelled, [1, 2]);
    assert.equal(controller._callback, null);
});

for (const operation of ["hide", "destroy"]) {
    test(`T1234: ${operation} during a visible tick retires its exact source`, () => {
        const fixture = refreshFixture(() => {
            if (operation === "hide") fixture.controller.setVisible(false);
            else fixture.controller.destroy();
        });
        fixture.controller.setVisible(true);
        assert.equal(soleTick(fixture.timers)(), false);
        assert.equal(fixture.timers.size, 0);
        assert.deepEqual(fixture.cancelled, [1]);
        fixture.controller.destroy();
    });

    test(`T1234: ${operation} during admission cancels the returned source id`, () => {
        const fixture = refreshFixture(() => {
            if (operation === "hide") fixture.controller.setVisible(false);
            else fixture.controller.destroy();
        }, tick => tick());
        fixture.controller.setVisible(true);
        assert.equal(fixture.timers.size, 0);
        assert.deepEqual(fixture.cancelled, [1]);
        fixture.controller.destroy();
    });
}

test("T1234: synchronous admission keeps a continuing source owned", () => {
    let updates = 0;
    const fixture = refreshFixture(() => updates++, tick => assert.equal(tick(), true));
    fixture.controller.setVisible(true);
    assert.equal(updates, 1);
    assert.equal(soleTick(fixture.timers)(), true);
    fixture.controller.destroy();
    assert.deepEqual(fixture.cancelled, [1]);
});

test("T1234: replacement during a tick survives obsolete completion", () => {
    const fixture = refreshFixture(() => {
        fixture.controller.setVisible(false);
        fixture.controller.setVisible(true);
    });
    fixture.controller.setVisible(true);
    const obsolete = soleTick(fixture.timers);
    assert.equal(obsolete(), false);
    assert.notEqual(soleTick(fixture.timers), obsolete);
    assert.equal(obsolete(), false);
    assert.deepEqual(fixture.cancelled, [1]);
    fixture.controller.destroy();
});

test("T1234: replacement during admission owns the only surviving source", () => {
    let admitting = true;
    const fixture = refreshFixture(() => {
        fixture.controller.setVisible(false);
        fixture.controller.setVisible(true);
    }, tick => {
        if (admitting) {
            admitting = false;
            tick();
        }
    });
    fixture.controller.setVisible(true);
    soleTick(fixture.timers);
    assert.deepEqual(fixture.cancelled, [1]);
    fixture.controller.destroy();
    assert.deepEqual(fixture.cancelled, [1, 2]);
});

test("T1234: stale callbacks cannot borrow a reused native source id", () => {
    const ticks = [];
    let updates = 0;
    const cancelled = [];
    const controller = new VisibleRefresh({
        callback: () => updates++, schedule: (_delay, tick) => { ticks.push(tick); return 1; },
        cancel: id => cancelled.push(id)
    });
    controller.setVisible(true);
    controller.setVisible(false);
    controller.setVisible(true);
    assert.equal(ticks[0](), false);
    assert.equal(ticks[1](), true);
    assert.equal(updates, 1);
    controller.destroy();
    assert.deepEqual(cancelled, [1, 1]);
});

test("T1234: failed admission clears ownership and permits a later retry", () => {
    const failure = new Error("source admission failed");
    let reject = true;
    const cancelled = [];
    const controller = new VisibleRefresh({ callback() {}, cancel: id => cancelled.push(id),
        schedule() { if (reject) throw failure; return 1; }
    });
    assert.throws(() => controller.setVisible(true), error => error === failure);
    assert.equal(controller._source, null);
    reject = false;
    controller.setVisible(true);
    controller.destroy();
    assert.deepEqual(cancelled, [1]);
});

test("T1234: rejected native ids never become live source ownership", () => {
    for (const id of [0, -1, NaN, Infinity, null, undefined, "1", 1.5]) {
        const controller = new VisibleRefresh({ callback() {}, schedule: () => id,
            cancel: () => assert.fail("no admitted source to cancel") });
        assert.throws(() => controller.setVisible(true), /not admitted/);
        assert.equal(controller._source, null);
        controller.destroy();
    }
});

test("T1234: callback exception retires its source and preserves error identity", () => {
    const failure = new Error("visible renderer failed");
    const fixture = refreshFixture(() => { throw failure; });
    fixture.controller.setVisible(true);
    const tick = soleTick(fixture.timers);
    assert.throws(tick, error => error === failure);
    assert.equal(fixture.timers.size, 0);
    assert.equal(tick(), false);
    assert.deepEqual(fixture.cancelled, [1]);
    fixture.controller.destroy();
});

test("T1234: throwing obsolete callback cannot cancel its replacement", () => {
    const failure = new Error("obsolete visible renderer failed");
    const fixture = refreshFixture(() => {
        fixture.controller.setVisible(false);
        fixture.controller.setVisible(true);
        throw failure;
    });
    fixture.controller.setVisible(true);
    assert.throws(soleTick(fixture.timers), error => error === failure);
    soleTick(fixture.timers);
    assert.deepEqual(fixture.cancelled, [1]);
    fixture.controller.destroy();
});

test("T1234: failed cancellation still fences the next native callback", () => {
    const failure = new Error("cancel failed");
    let tick;
    const controller = new VisibleRefresh({ callback: () => assert.fail("hidden callback"),
        schedule: (_delay, callback) => { tick = callback; return 1; },
        cancel: () => { throw failure; }
    });
    controller.setVisible(true);
    assert.throws(() => controller.setVisible(false), error => error === failure);
    assert.equal(tick(), false, "native loop removes the fenced callback on its next dispatch");
    controller.destroy();
});
