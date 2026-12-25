(() => {
  const source = document.querySelector('#source');
  const result = document.querySelector('#result');
  const undoButton = document.querySelector('#undo');
  const redoButton = document.querySelector('#redo');
  const history = [{ source: '', result: '' }];
  let historyIndex = 0;
  let inputTimer;
  let toastTimer;
  const han =
    '[\\u3400-\\u4dbf\\u4e00-\\u9fff\\uf900-\\ufaff\\u{20000}-\\u{323af}]';
  const horizontal = /[ \t\u3000\u00a0]/;
  const horizontalRun = /[ \t\u3000\u00a0]+/g;

  function showToast(message) {
    const toast = document.querySelector('#toast');
    toast.textContent = message;
    toast.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toast.classList.remove('show'), 1800);
  }

  function updateCounts() {
    document.querySelector('#source-count').textContent =
      `${source.value.length} 字符`;
    document.querySelector('#result-count').textContent =
      `${result.value.length} 字符`;
  }

  function saveHistory() {
    clearTimeout(inputTimer);
    const state = { source: source.value, result: result.value };
    if (
      history[historyIndex]?.source === state.source &&
      history[historyIndex]?.result === state.result
    )
      return;
    history.splice(historyIndex + 1);
    history.push(state);
    if (history.length > 100) history.shift();
    historyIndex = history.length - 1;
    updateHistoryButtons();
  }

  function scheduleHistory() {
    clearTimeout(inputTimer);
    inputTimer = setTimeout(saveHistory, 350);
  }

  function updateHistoryButtons() {
    undoButton.disabled = historyIndex <= 0;
    redoButton.disabled = historyIndex >= history.length - 1;
  }

  function restore(index) {
    clearTimeout(inputTimer);
    historyIndex = index;
    source.value = history[index].source;
    result.value = history[index].result;
    updateCounts();
    updateHistoryButtons();
  }

  function splitLines(text, transform) {
    let fence = null;
    return text.split(/(\r\n|\r|\n)/).reduce((out, part, index, parts) => {
      if (index % 2) return out + part;
      const opening = part.match(/^ {0,3}(`{3,}|~{3,})(.*)$/);
      if (fence) {
        if (
          new RegExp(`^ {0,3}${fence.char}{${fence.length},}[ \\t]*$`).test(
            part,
          )
        )
          fence = null;
        return out + part;
      }
      if (opening && !(opening[1][0] === '`' && opening[2].includes('`'))) {
        fence = { char: opening[1][0], length: opening[1].length };
        return out + part;
      }
      return out + transform(part);
    }, '');
  }

  function protectCode(text, callback) {
    const saved = [];
    const protectedText = text.replace(
      /(`+)([\s\S]*?)(\1)/g,
      (whole, ticks, body) => {
        const marker = `\uE000${saved.length}\uE001`;
        saved.push(whole);
        return marker;
      },
    );
    return saved.reduce(
      (out, code, i) => out.replace(`\uE000${i}\uE001`, code),
      callback(protectedText),
    );
  }

  function addPrefix(line) {
    const leading = line.match(/^[ \t\u3000\u00a0]*/)[0];
    let rest = line.slice(leading.length);
    let prefix = leading;
    while (rest) {
      const heading = rest.match(/^(#{1,6})(?=[^\s#])/);
      if (heading) {
        prefix += `${heading[1]} `;
        rest = rest.slice(heading[0].length);
        continue;
      }
      const number = rest.match(
        /^(?:\(\d{1,9}\)|\d{1,9}\)|\d{1,9}\.(?!\d)|(?:\d+\.)+\d+\.?)/,
      );
      if (!number || number[0].length >= rest.length) break;
      const next = rest[number[0].length];
      if (horizontal.test(next)) break;
      if (
        new RegExp(`^${han}$`, 'u').test(next) ||
        /^[A-Za-z0-9]$/.test(next)
      ) {
        prefix += `${number[0]} `;
        rest = rest.slice(number[0].length);
        continue;
      }
      break;
    }
    return prefix + rest;
  }

  function addSpaces(text) {
    return splitLines(text, (line) =>
      protectCode(addPrefix(line), (value) => {
        const word = '[0-9A-Za-z\\uE000-\\uF8FF]';
        let spaced = value.replace(
          new RegExp(`(${han})(${word})`, 'gu'),
          '$1 $2',
        );
        spaced = spaced.replace(new RegExp(`(${word})(${han})`, 'gu'), '$1 $2');
        return spaced.replace(
          new RegExp('([A-Za-z][A-Za-z0-9]*[+#]+)(' + han + ')', 'gu'),
          '$1 $2',
        );
      }),
    );
  }

  function cleanPlain(line) {
    const active = new Set();
    for (const match of line.matchAll(/—{2,}|…{2,}|\.{6,}/g)) {
      for (let i = match.index; i < match.index + match[0].length; i++)
        active.add(i);
    }
    const zhRe = new RegExp(
      `^${han}$|^[\\u3001-\\u303f\\uff01-\\uff0f\\uff1a-\\uff20\\uff3b-\\uff40\\uff5b-\\uff65\\uffe0-\\uffe6]$`,
      'u',
    );
    const isZh = (char, index) => active.has(index) || zhRe.test(char);
    let output = '';
    for (let i = 0; i < line.length;) {
      if (!horizontal.test(line[i])) {
        output += line[i++];
        continue;
      }
      let end = i + 1;
      while (end < line.length && horizontal.test(line[end])) end++;
      const left = i > 0 && isZh(line[i - 1], i - 1);
      const right = end < line.length && isZh(line[end], end);
      const bracket =
        (i > 0 && '([{'.includes(line[i - 1])) ||
        (end < line.length && ')]}'.includes(line[end]));
      if (!left && !right && !bracket) output += line.slice(i, end);
      i = end;
    }
    return output.replace(/[ \t\u3000\u00a0]+$/, '');
  }

  function cleanSpaces(text) {
    return splitLines(text, (line) => {
      const prefixMatch = line.match(/^[ \t\u3000\u00a0]*/)[0];
      let position = prefixMatch.length;
      const prefixes = [
        /^>[ \t\u3000\u00a0]*/,
        /^#{1,6}[ \t\u3000\u00a0]+/,
        /^[-+*][ \t\u3000\u00a0]+(?:\[[ xX]\][ \t\u3000\u00a0]+)?/,
        /^\d{1,9}[.)][ \t\u3000\u00a0]+(?:\[[ xX]\][ \t\u3000\u00a0]+)?/,
        /^\d+(?:\.\d+)+\.?[ \t\u3000\u00a0]+/,
        /^\(\d{1,9}\)[ \t\u3000\u00a0]+/,
      ];
      let found;
      do {
        found = false;
        for (const regex of prefixes) {
          const match = line.slice(position).match(regex);
          if (match) {
            position += match[0].length;
            found = true;
            break;
          }
        }
      } while (found);
      const prefix = line.slice(0, position);
      return prefix + protectCode(line.slice(position), cleanPlain);
    });
  }

  source.addEventListener('input', () => {
    updateCounts();
    scheduleHistory();
  });
  result.addEventListener('input', () => {
    updateCounts();
    scheduleHistory();
  });
  document.querySelector('#add').addEventListener('click', () => {
    saveHistory();
    result.value = addSpaces(source.value);
    updateCounts();
    saveHistory();
  });
  document.querySelector('#clean').addEventListener('click', () => {
    saveHistory();
    result.value = cleanSpaces(source.value);
    updateCounts();
    saveHistory();
  });
  undoButton.addEventListener('click', () => {
    if (historyIndex > 0) restore(historyIndex - 1);
  });
  redoButton.addEventListener('click', () => {
    if (historyIndex < history.length - 1) restore(historyIndex + 1);
  });
  document.addEventListener('keydown', (event) => {
    if (!(event.ctrlKey || event.metaKey)) return;
    if (event.key.toLowerCase() === 'z' && !event.shiftKey) {
      event.preventDefault();
      undoButton.click();
    }
    if (
      event.key.toLowerCase() === 'y' ||
      (event.key.toLowerCase() === 'z' && event.shiftKey)
    ) {
      event.preventDefault();
      redoButton.click();
    }
  });
  document.querySelector('#clear').addEventListener('click', () => {
    if (!source.value && !result.value) return;
    saveHistory();
    source.value = '';
    result.value = '';
    updateCounts();
    saveHistory();
    source.focus();
  });
  document
    .querySelector('#file-input')
    .addEventListener('change', async (event) => {
      const file = event.target.files[0];
      if (!file) return;
      try {
        let text = await file.text();
        if (text.charCodeAt(0) === 0xfeff) text = text.slice(1);
        saveHistory();
        source.value = text;
        result.value = '';
        updateCounts();
        saveHistory();
        showToast(`已载入 ${file.name}`);
      } catch {
        showToast('文件读取失败');
      }
      event.target.value = '';
    });
  document.querySelector('#copy').addEventListener('click', async () => {
    if (!result.value) {
      showToast('结果为空');
      return;
    }
    try {
      await navigator.clipboard.writeText(result.value);
      showToast('已复制到剪贴板');
    } catch {
      result.focus();
      result.select();
      document.execCommand('copy');
      showToast('已复制到剪贴板');
    }
  });
  document.querySelector('#download').addEventListener('click', () => {
    if (!result.value) {
      showToast('结果为空');
      return;
    }
    const blob = new Blob([result.value], { type: 'text/plain;charset=utf-8' });
    const link = document.createElement('a');
    link.href = URL.createObjectURL(blob);
    link.download = '整理结果.txt';
    link.click();
    URL.revokeObjectURL(link.href);
  });
  updateHistoryButtons();
})();
