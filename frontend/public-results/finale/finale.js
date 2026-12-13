(() => {
  'use strict'

  const journey = document.querySelector('.reveal-journey')
  const stage = document.querySelector('.reveal-stage')
  const cue = document.querySelector('.scroll-cue')
  const skip = document.querySelector('#skip-intro')
  const standingsTitle = document.querySelector('#standings-title')
  const replay = document.querySelector('.replay-action')
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)')
  const stones = [
    { element: document.querySelector('.plinth-port.third'), start: .23, end: .39 },
    { element: document.querySelector('.plinth-port.second'), start: .46, end: .62 },
    { element: document.querySelector('.plinth-port.champion'), start: .69, end: .86 },
  ]
  const clamp = (value) => Math.max(0, Math.min(1, value))
  const ease = (value) => {
    const t = clamp(value)
    return t * t * (3 - 2 * t)
  }
  let scrollLength = 0

  function syncMotion() {
    const active = !reducedMotion.matches && CSS.supports('position', 'sticky')
    journey.classList.toggle('scroll-story', active)
    cue.hidden = !active
    scrollLength = active ? journey.offsetHeight - stage.offsetHeight : 0
    updateStory(scrollLength ? -journey.getBoundingClientRect().top / scrollLength : 1)
  }

  function updateStory(progress) {
    const opening = 1 - ease((progress - .045) / .15)
    stage.style.setProperty('--opening-opacity', opening.toFixed(3))
    stage.style.setProperty('--camera-scale', (1 + .09 * (1 - opening)).toFixed(3))
    stage.style.setProperty('--copy-shift', (-26 * (1 - opening)).toFixed(1) + 'px')

    let movement = 0
    for (const stone of stones) {
      const rise = ease((progress - stone.start) / (stone.end - stone.start))
      const inscription = ease((rise - .44) / .45)
      stone.element.style.setProperty('--stone-shift', (100 * (1 - rise)).toFixed(2) + '%')
      stone.element.style.setProperty('--inscription', inscription.toFixed(3))
      movement = Math.max(movement, Math.sin(Math.PI * rise))
    }
    const emerald = ease((progress - .69) / .22)
    stage.style.setProperty('--podium-light', (.13 + .53 * emerald + .27 * movement).toFixed(3))
    stage.style.setProperty('--fog-width', (1 + .18 * movement).toFixed(3))
    const label = progress < .13 ? 'Scroll to reveal' : progress < .91 ? 'Continue scrolling' : 'Final standings'
    if (cue.firstElementChild.textContent !== label) cue.firstElementChild.textContent = label
    journey.classList.toggle('settled', scrollLength > 0 && progress >= .91)
  }

  function focusStandings() {
    // Focus the destination after the browser has followed the in-page link.
    window.requestAnimationFrame(() => standingsTitle.focus({ preventScroll: true }))
  }

  skip.addEventListener('click', focusStandings)
  cue.addEventListener('click', (event) => {
    const progress = -journey.getBoundingClientRect().top / scrollLength
    const next = [.21, .41, .64, .9].find((beat) => beat > progress + .015)
    if (next === undefined) {
      focusStandings()
      return
    }
    event.preventDefault()
    window.scrollBy({ top: (next - progress) * scrollLength, behavior: 'smooth' })
  })

  replay.addEventListener('click', (event) => {
    event.preventDefault()
    if (window.location.hash) {
      window.history.replaceState(null, '', window.location.pathname + window.location.search)
    }
    journey.scrollIntoView({ behavior: 'auto' })
    if (!cue.hidden) cue.focus({ preventScroll: true })
    else document.querySelector('.opening-title').focus({ preventScroll: true })
    scheduleScroll()
  })

  const detailsToggle = document.querySelector('.details-toggle')
  const resultsTable = document.querySelector('#results-table')
  resultsTable.classList.add('compact')
  detailsToggle.hidden = false
  detailsToggle.addEventListener('click', () => {
    const expanded = detailsToggle.getAttribute('aria-expanded') === 'true'
    resultsTable.classList.toggle('compact', expanded)
    detailsToggle.setAttribute('aria-expanded', String(!expanded))
    detailsToggle.firstElementChild.textContent = expanded ? 'View detailed results' : 'Hide detailed results'
  })

  const creditButtons = Array.from(document.querySelectorAll('.credit-stone'))
  const creditReveal = document.querySelector('.credit-reveal')
  let selectedCredit = null
  creditButtons.forEach((button) => {
    button.disabled = false
    button.addEventListener('click', () => {
      const next = selectedCredit === button ? null : button
      if (selectedCredit) selectedCredit.setAttribute('aria-pressed', 'false')
      selectedCredit = next
      creditReveal.textContent = ''
      if (!next) return
      next.setAttribute('aria-pressed', 'true')
      const name = document.createElement('span')
      name.textContent = next.querySelector('.credit-name').textContent
      creditReveal.appendChild(name)
    })
  })

  const convergence = document.querySelector('.convergence')
  let scrollFrame = 0

  function updateScroll() {
    scrollFrame = 0
    if (scrollLength) {
      const position = journey.getBoundingClientRect()
      updateStory(clamp(-position.top / scrollLength))
    }

    if (reducedMotion.matches) return
    const center = convergence.getBoundingClientRect().top + convergence.offsetHeight / 2
    const start = window.innerHeight * 0.98
    const remainingScroll = document.documentElement.scrollHeight - window.innerHeight - window.scrollY
    const finalCenter = center - remainingScroll
    const distance = Math.max(1, start - finalCenter)
    const progress = Math.max(0, Math.min(1, (start - center) / distance))
    convergence.style.setProperty('--convergence-progress', progress.toFixed(3))
  }

  function scheduleScroll() {
    if (!scrollFrame) scrollFrame = window.requestAnimationFrame(updateScroll)
  }

  window.addEventListener('scroll', scheduleScroll, { passive: true })
  window.addEventListener('resize', () => {
    syncMotion()
    scheduleScroll()
  })
  if (reducedMotion.addEventListener) reducedMotion.addEventListener('change', syncMotion)
  else reducedMotion.addListener(syncMotion)
  syncMotion()
  scheduleScroll()

  if ('IntersectionObserver' in window && !reducedMotion.matches) {
    const observer = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (!entry.isIntersecting) return
        entry.target.classList.add('in-view')
        observer.unobserve(entry.target)
      })
    }, { threshold: 0.12 })
    document.querySelectorAll('main > section').forEach((section) => {
      section.classList.add('observed')
      observer.observe(section)
    })
  }

})()
