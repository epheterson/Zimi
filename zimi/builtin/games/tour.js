/* ZimiGames: Watch and learn for the games that have no moves to replay (a quiz, a race, a puzzle with a hidden answer). Our own
   code, GPL-3.0. A game tells one round as a list of steps, each a sentence and the thing it names being done on the real page:

     ZimiTour.play(ctl, steps, alive, endText)   offers each step in turn through the Watch driver, then finishes with endText
     ZimiTour.mark(el)                           rings the part of the page the sentence points at (one at a time); mark(null) clears it
     ZimiTour.text(key, vars)                    the page's words

   A step is { text, run }. alive() says the demo is still the one running (the player may have taken over). */
(function (root) {
  'use strict';
  var MARK = 'gs-tour-mark', marked = null;
  var T = function (key, vars) { return root.ZimiText ? root.ZimiText.T(key, vars) : key; };

  function mark(el) {
    if (marked) marked.classList.remove(MARK);
    marked = el || null;
    if (marked) marked.classList.add(MARK);
  }

  function play(ctl, steps, alive, endText) {
    (function next(i) {
      if (!alive()) return;
      if (i >= steps.length) { mark(null); ctl.finish(endText); return; }
      ctl.offer(steps[i].text, function () {
        if (!alive()) return;
        steps[i].run();
        next(i + 1);
      });
    })(0);
  }

  // The multiple-choice round (Quizzical and the round games): the card read, a right answer tapped, Next, a wrong answer tapped, the end.
  //   o = { how, qs: [q0, q1], label(c, q), answer(i), advance(), card, choices, next, tail(last) -> a node to show or null }
  function quizSteps(o) {
    var q0 = o.qs[0], q1 = o.qs[1], right = q0.choices.indexOf(q0.answer), out = [];
    function add(text, run) { out.push({ text: text, run: run }); }
    function name(c, q) { return o.label(c, q); }
    add(T(o.how), function () { mark(o.card); });
    add(T('explain.rk.pick', { answer: name(q0.answer, q0) }), function () { o.answer(right); mark(o.choices.children[right]); });
    add(T('explain.rk.next'), function () { mark(o.next); o.advance(); });
    if (q1) {
      var wrong = q1.choices.findIndex(function (c, k) { return k !== q1.choices.indexOf(q1.answer); });
      add(T('explain.rk.wrong', { pick: name(q1.choices[wrong], q1), answer: name(q1.answer, q1) }), function () { o.answer(wrong); mark(o.choices.children[wrong]); });
    }
    add(T('explain.rk.end'), function () { mark(null); o.tail(q1 || q0); });
    return out;
  }

  // The park and restore every tour game does the same way: the player's game set aside, the page locked, the demo played, the page
  // unlocked and the game put back. A game's watch spec is { script: 'tour.js', unit: 'step', tour: function () { return ZimiTour.session({...}); } };
  // the shell calls tour() once tour.js is here, and answers ZimiShell.isWatching() and ZimiShell.defer(v) for the rest.
  //   main      what to lock while the demo runs: a selector, an element, a function returning one, or a list of those
  //   park()    returns the player's game, set aside
  //   demo(ctl, parked) sets the demo's state up; may return a promise (a picture or a route to wait for) whose value goes to steps and done
  //   steps(v)  the tour's steps; done: the closing sentence, or a function of v; failed: said instead if demo()'s promise rejects
  //   restore(back, late, kind)  puts the game back from what park() returned; late is what the game finished building meanwhile
  //   takeover  true when restore() really hands the demo's round over on Take over; otherwise Take over is a Stop (the
  //             player's own round comes back, and keeps its credit)
  function session(o) {
    var watching = null, parked = null;
    function lock(on) {
      [].concat(typeof o.main === 'function' ? o.main() : o.main).forEach(function (m) {
        var el = typeof m === 'string' ? document.querySelector(m) : m;
        if (el) el.inert = on;
      });
    }
    function begin(ctl, v) {
      play(ctl, o.steps(v), function () { return watching === ctl; }, typeof o.done === 'function' ? o.done(v) : o.done);
    }
    return {
      start: function (ctl) {
        parked = o.park(); watching = ctl; lock(true);
        var v = o.demo ? o.demo(ctl, parked) : null;
        if (!v || typeof v.then !== 'function') return begin(ctl, v);
        v = v.then(function (got) { if (watching === ctl) begin(ctl, got); });
        if (o.failed) v.catch(function () { if (watching === ctl) ctl.finish(o.failed); });
      },
      stop: function (kind, wasPending, late) {
        var back = parked; parked = watching = null;
        mark(null); lock(false);
        o.restore(back, late, kind);
      },
      takeover: !!o.takeover
    };
  }

  root.ZimiTour = { session: session, play: play, mark: mark, text: T, quizSteps: quizSteps };
  if (typeof module !== 'undefined' && module.exports) module.exports = root.ZimiTour;
})(typeof globalThis !== 'undefined' ? globalThis : this);
