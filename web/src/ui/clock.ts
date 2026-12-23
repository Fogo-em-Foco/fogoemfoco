function clock(timeZone: string) {
  return new Intl.DateTimeFormat('en-GB', { timeZone, hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
}

// Nos nomes "Etc/", o sinal é invertido: Etc/GMT+3 é GMT-3.
export const CLOCKS = [
  { label: 'UTC', format: clock('UTC') },
  { label: 'GMT-3', format: clock('Etc/GMT+3') },
]
