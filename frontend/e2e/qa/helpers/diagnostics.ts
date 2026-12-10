import { expect, type Page } from '@playwright/test'

export const VIEWPORTS = {
  desktop: { width: 1440, height: 900 },
  tablet: { width: 768, height: 1024 },
  mobile: { width: 390, height: 844 },
} as const

export interface DiagnosticsTracker {
  consoleErrors: string[]
  pageErrors: string[]
  serverErrors: string[]
  allowConsoleError: (pattern: RegExp) => void
  assertClean: () => void
  reset: () => void
}

export function attachDiagnostics(page: Page): DiagnosticsTracker {
  const consoleErrors: string[] = []
  const pageErrors: string[] = []
  const serverErrors: string[] = []
  const allowedConsolePatterns: RegExp[] = []

  page.on('console', message => {
    if (message.type() !== 'error') return
    const text = message.text()
    if (allowedConsolePatterns.some(pattern => pattern.test(text))) return
    consoleErrors.push(text)
  })
  page.on('pageerror', error => {
    pageErrors.push(error.message)
  })
  page.on('response', response => {
    if (response.status() >= 500) {
      serverErrors.push(`${response.status()} ${response.url()}`)
    }
  })

  return {
    consoleErrors,
    pageErrors,
    serverErrors,
    allowConsoleError(pattern: RegExp) {
      allowedConsolePatterns.push(pattern)
    },
    assertClean() {
      expect(pageErrors, 'Uncaught page errors').toEqual([])
      expect(consoleErrors, 'Browser console errors').toEqual([])
      expect(serverErrors, 'Unexpected 5xx responses').toEqual([])
    },
    reset() {
      consoleErrors.length = 0
      pageErrors.length = 0
      serverErrors.length = 0
    },
  }
}

export async function assertNoHorizontalOverflow(page: Page, contextLabel = 'page'): Promise<void> {
  const metrics = await page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    innerWidth: window.innerWidth,
  }))
  expect(
    metrics.scrollWidth,
    `Horizontal overflow on ${contextLabel}: scrollWidth=${metrics.scrollWidth} > innerWidth=${metrics.innerWidth}`,
  ).toBeLessThanOrEqual(metrics.innerWidth)
}

export async function assertHealthyLayout(page: Page, contextLabel = 'page'): Promise<void> {
  await assertNoHorizontalOverflow(page, contextLabel)

  const brokenImages = () => page.evaluate(() => {
    return Array.from(document.querySelectorAll('img'))
      .filter(img => {
        const style = window.getComputedStyle(img)
        return style.display !== 'none' && style.visibility !== 'hidden' && img.getClientRects().length > 0
      })
      .filter(img => !img.complete || img.naturalWidth === 0)
      .map(img => img.currentSrc || img.alt || 'unknown-img')
  })
  await expect.poll(brokenImages, { message: `Broken visible images on ${contextLabel}` }).toEqual([])

  const clippedControls = await page.evaluate(() => {
    const vw = window.innerWidth
    return Array.from(document.querySelectorAll('button, input, select, textarea'))
      .filter(el => {
        if (el.closest('.ops-table-scroll, .rs-board-scroll')) return false
        const style = window.getComputedStyle(el)
        if (style.display === 'none' || style.visibility === 'hidden') return false
        const rect = el.getBoundingClientRect()
        return rect.width > 0 && rect.height > 0
      })
      .map(el => {
        const rect = el.getBoundingClientRect()
        return {
          text: (el.textContent || el.getAttribute('aria-label') || el.tagName).trim().slice(0, 40),
          left: Math.round(rect.left),
          right: Math.round(rect.right),
          width: Math.round(rect.width),
          height: Math.round(rect.height),
          vw,
        }
      })
      .filter(item => item.width < 4 || item.height < 4 || item.left < -4 || item.right > item.vw + 4)
  })
  expect(clippedControls, `Clipped or zero-sized interactive controls on ${contextLabel}`).toEqual([])
}
