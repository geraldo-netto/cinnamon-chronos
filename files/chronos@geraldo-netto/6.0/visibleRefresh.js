// Chronos Calendar — a Cinnamon calendar applet.
// Copyright (C) Geraldo Netto <geraldonetto@gmail.com> and contributors.
// Derived from calendar@ccprog (Claus Colloseus) and
// calendar@simonwiles.net (Simon Wiles).
//
// SPDX-License-Identifier: GPL-2.0-or-later
// This program comes with ABSOLUTELY NO WARRANTY. See the LICENSE file beside
// this one, or <https://www.gnu.org/licenses/old-licenses/gpl-2.0.html>.

// One source while current information is visible. Native scheduling belongs
// to the injected adapter; this controller holds no actors or settings. Each
// admission has its own identity, independent of native source-id reuse.
class VisibleRefresh {
    constructor({ schedule, cancel, callback }) {
        this._scheduleSource = schedule;
        this._cancelSource = cancel;
        this._callback = callback;
        this._source = null;
        this._visible = false;
        this._destroyed = false;
    }

    setVisible(visible) {
        if (this._destroyed) return;
        this._visible = Boolean(visible);
        if (!this._visible) {
            this._cancel(this._source);
        } else if (!this._source) {
            this._arm();
        }
    }

    _current(source) {
        return !this._destroyed && this._visible && this._source === source;
    }

    _arm() {
        const source = { id: 0 };
        this._source = source;
        try {
            const id = this._scheduleSource(1000, () => this._tick(source));
            if (!Number.isInteger(id) || id <= 0) {
                throw new Error("Visible refresh source was not admitted");
            }
            source.id = id;
            // A synchronous callback may hide, destroy or replace this source
            // before its native id becomes available for cancellation.
            if (!this._current(source)) this._cancelSource(id);
        } catch (error) {
            this._cancel(source);
            throw error;
        }
    }

    _tick(source) {
        if (!this._current(source)) return false;
        try {
            this._callback();
        } catch (error) {
            this._cancel(source);
            throw error;
        }
        return this._current(source);
    }

    _cancel(source) {
        if (!source || this._source !== source) return;
        this._source = null;
        if (source.id > 0) this._cancelSource(source.id);
    }

    destroy() {
        this._destroyed = true;
        this._visible = false;
        this._callback = null;
        this._cancel(this._source);
    }
}

if (typeof module !== "undefined") {
    module.exports = { VisibleRefresh };
}
