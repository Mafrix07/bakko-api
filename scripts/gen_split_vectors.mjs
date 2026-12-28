// Génère tests/fixtures/split_vectors.json à partir du code de la PWA (source de vérité
// côté téléphone) : node scripts/gen_split_vectors.mjs ../bakko-app/src/services/ticketService.ts
import { writeFileSync } from 'node:fs'
import { pathToFileURL } from 'node:url'
import { resolve } from 'node:path'

const src = resolve(process.argv[2] ?? '../bakko-app/src/services/ticketService.ts')
const { splitOf, TICKET_VALUE, PLATFORM_POINTS } = await import(pathToFileURL(src).href)

const amounts = [100, 101, 150, 199, 250, 999, 1000, 1001, 1234, 2500, 2550, 3333, 9999, 10000, 12345, 99999, 250000, 499999, 500000]
const rates = [1, 3, 5, 6, 7, 10, 12, 15, 20, 25, 30, 35, 50]
const vectors = []
for (const amount of amounts) for (const rate of rates) vectors.push({ amount, rate, ...splitOf(amount, rate) })
writeFileSync('tests/fixtures/split_vectors.json', JSON.stringify({ ticket_value: TICKET_VALUE, platform_points: PLATFORM_POINTS, vectors }, null, 0))
console.log(`${vectors.length} vecteurs (ticket ${TICKET_VALUE} F, +${PLATFORM_POINTS} points)`)
