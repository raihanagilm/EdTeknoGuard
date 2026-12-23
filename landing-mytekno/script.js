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
