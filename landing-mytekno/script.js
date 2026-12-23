(() => {
    if (!('IntersectionObserver' in window)) return;

    const targets = document.querySelectorAll([
      'main section > .wrap > .head-with-mascot',
      'main section > .wrap > .section-head',
      '.start-steps > .start-step',
      '.steps-4 > figure',
      '.split > .feature-text',
      '.split > .pair',
      '.two-col > .col',
      '#kendala > .wrap > .pair',
      '#hubungi .contact-box > *'
    ].join(','));

    const observer = new IntersectionObserver(entries => {
      entries.forEach(entry => {
        if (!entry.isIntersecting) return;
        entry.target.classList.add('is-visible');
        observer.unobserve(entry.target);
      });
    }, { threshold: 0.12, rootMargin: '0px 0px -6% 0px' });

    targets.forEach(target => {
      const siblings = Array.from(target.parentElement.children).filter(element =>
        element.matches('.start-step, .steps-4 > figure, .feature-text, .pair, .two-col > .col, .contact-box > *')
      );
      const position = siblings.indexOf(target);
      if (target.matches('.feature-text')) target.classList.add('scroll-reveal--from-start');
      else if (target.matches('.split > .pair')) target.classList.add('scroll-reveal--from-end');
      else if (target.matches('.start-step, .steps-4 > figure, .two-col > .col')) target.classList.add('scroll-reveal--sequence');
      if (position > 0) {
        const isScreenSequence = target.matches('.steps-4 > figure');
        const gap = isScreenSequence ? 280 : 65;
        const maxDelay = isScreenSequence ? 840 : 180;
        target.style.setProperty('--scroll-reveal-delay', `${Math.min(position * gap, maxDelay)}ms`);
      }
      target.classList.add('scroll-reveal');
      observer.observe(target);
    });
  })();

(() => {
    const STORAGE_KEY = 'mytekno_apk_downloaded_at';
    const COOLDOWN_SECONDS = 15;
    const downloadLinks = Array.from(document.querySelectorAll('a[download="MyTekno.apk"]'));
    if (!downloadLinks.length) return;

    let hasDownloadedInMemory = false;
    let cooldownUntil = 0;
    let cooldownTimer = null;
    let pendingTarget = null;
    let modalEl = null;

    const originalMarkup = new Map();
    downloadLinks.forEach((link) => {
      originalMarkup.set(link, link.innerHTML);
    });

    const hasDownloadedBefore = () => {
      if (hasDownloadedInMemory) return true;
      try {
        return Boolean(window.localStorage.getItem(STORAGE_KEY));
      } catch (_) {
        return false;
      }
    };

    const markDownloaded = () => {
      hasDownloadedInMemory = true;
      try {
        window.localStorage.setItem(STORAGE_KEY, String(Date.now()));
      } catch (_) {
        // Fallback in-memory tetap aktif saat private mode memblokir localStorage
      }
    };

    const setButtonsCooldownText = (remaining) => {
      downloadLinks.forEach((link) => {
        if (remaining > 0) {
          link.setAttribute('aria-disabled', 'true');
          link.classList.add('is-cooling-down');
          link.textContent = `Mengunduh... (${remaining} dtk)`;
        } else {
          link.removeAttribute('aria-disabled');
          link.classList.remove('is-cooling-down');
          const orig = originalMarkup.get(link);
          if (orig) link.innerHTML = orig;
        }
      });
    };

    const startCooldown = () => {
      cooldownUntil = Date.now() + COOLDOWN_SECONDS * 1000;
      if (cooldownTimer) window.clearInterval(cooldownTimer);

      const tick = () => {
        const remaining = Math.ceil((cooldownUntil - Date.now()) / 1000);
        if (remaining <= 0) {
          window.clearInterval(cooldownTimer);
          cooldownTimer = null;
          setButtonsCooldownText(0);
          return;
        }
        setButtonsCooldownText(remaining);
      };

      tick();
      cooldownTimer = window.setInterval(tick, 1000);
    };

    const triggerProgrammaticDownload = (href, filename) => {
      const temp = document.createElement('a');
      temp.href = href;
      temp.setAttribute('download', filename || 'MyTekno.apk');
      temp.style.display = 'none';
      document.body.appendChild(temp);
      temp.click();
      document.body.removeChild(temp);
    };

    const ensureModal = () => {
      if (modalEl) return modalEl;

      const dialog = document.createElement('dialog');
      dialog.className = 'dl-modal';
      dialog.setAttribute('aria-labelledby', 'dl-modal-title');
      dialog.setAttribute('aria-describedby', 'dl-modal-desc');

      const card = document.createElement('div');
      card.className = 'dl-modal-card';

      const title = document.createElement('h3');
      title.id = 'dl-modal-title';
      title.className = 'dl-modal-title';
      title.textContent = 'Unduh ulang MyTekno?';

      const desc = document.createElement('p');
      desc.id = 'dl-modal-desc';
      desc.className = 'dl-modal-desc';
      desc.textContent =
        'File MyTekno.apk sudah pernah diunduh sebelumnya. Cek folder Unduhan HP Anda terlebih dahulu, atau pilih Unduh Lagi jika perlu mengunduh ulang.';

      const actions = document.createElement('div');
      actions.className = 'dl-modal-actions';

      const cancelBtn = document.createElement('button');
      cancelBtn.type = 'button';
      cancelBtn.className = 'dl-modal-btn dl-modal-btn--secondary';
      cancelBtn.textContent = 'Batal';

      const confirmBtn = document.createElement('button');
      confirmBtn.type = 'button';
      confirmBtn.className = 'dl-modal-btn dl-modal-btn--primary';
      confirmBtn.textContent = 'Unduh Lagi';

      cancelBtn.addEventListener('click', () => {
        pendingTarget = null;
        dialog.close();
      });

      confirmBtn.addEventListener('click', () => {
        const target = pendingTarget;
        pendingTarget = null;
        dialog.close();
        if (!target || Date.now() < cooldownUntil) return;
        markDownloaded();
        startCooldown();
        triggerProgrammaticDownload(target.href, target.download);
      });

      dialog.addEventListener('click', (event) => {
        if (event.target === dialog) {
          pendingTarget = null;
          dialog.close();
        }
      });

      actions.appendChild(cancelBtn);
      actions.appendChild(confirmBtn);
      card.appendChild(title);
      card.appendChild(desc);
      card.appendChild(actions);
      dialog.appendChild(card);
      document.body.appendChild(dialog);

      modalEl = dialog;
      return dialog;
    };

    downloadLinks.forEach((link) => {
      link.addEventListener('click', (event) => {
        if (Date.now() < cooldownUntil) {
          event.preventDefault();
          return;
        }

        if (hasDownloadedBefore()) {
          event.preventDefault();
          const href = link.getAttribute('href') || 'assets/MyTekno.apk';
          const downloadName = link.getAttribute('download') || 'MyTekno.apk';

          const dialog = ensureModal();
          if (typeof dialog.showModal === 'function') {
            pendingTarget = { href, download: downloadName };
            dialog.showModal();
          } else if (
            window.confirm(
              'File MyTekno.apk sudah pernah diunduh sebelumnya. Ingin mengunduh lagi?'
            )
          ) {
            markDownloaded();
            startCooldown();
            triggerProgrammaticDownload(href, downloadName);
          }
          return;
        }

        // Unduhan pertama: biarkan navigasi download bawaan berjalan, catat status & mulai cooldown
        markDownloaded();
        startCooldown();
      });
    });
  })();
