# Sample master data

All data in this directory is synthetic demo data. Names, references,
registration numbers, barcodes, and product details are fictional and are
intended only for local or staging demonstrations of a Pakistani rice mill.

## Files and import order

The MDM CSV importer accepts one entity type per upload and validates
references against data that already exists in the organization. Import the
files in dependency order:

1. **Provision the standard unit catalogue first.** As an organization admin,
   call `POST /api/v1/mdm/units/provision-standard?org_id=<ORG_UUID>` so the
   standard SI units (`KG`, `TONNE`, `QUINTAL`, `PC`, `HR`, `MIN`, ...) exist.
2. Upload the files below through **Master data -> Imports & data exchange ->
   Upload CSV**, selecting the matching entity type for each file. Preview,
   approve, and execute each job before starting the next.

| Order | Entity type | File | Rows | Contents |
| --- | --- | --- | --- | --- |
| 1 | Units | `units.csv` | 3 | Custom commercial units: `MAUND`, `SEER`, and `BAG` |
| 2 | Product categories | `product_categories.csv` | 11 | Rice, by-product, packaging, and service hierarchy (parents first) |
| 3 | Product attributes | `product_attributes.csv` | 8 | Processing style, rice class, polish level, quality ranges, and flags |
| 4 | Parties | `parties.csv` | 40 | 20 supplier/service organizations and 20 individual growers |
| 5 | Products | `products.csv` | 11 | Milled rice, by-products, packaging goods, and a milling service |
| 6 | Product units | `product_units.csv` | 30 | Permitted units per product; the first row per product is its base unit |
| 7 | Product conversions | `product_conversions.csv` | 8 | Product-scoped bag-to-kilogram packaging conversions |

### Notes

- `units.csv` contains **custom** units only. Standard codes such as `KG` or
  `PC` are reserved and are rejected by the unit importer. `MAUND` uses the
  repository's documented historical factor `37.32417216` kg and `SEER` is one
  fortieth of a maund. An organization that uses a 40 kg commercial maund must
  change the `MAUND` factor before importing, because unit factors are
  immutable after creation.
- `product_units.csv` uses `KG` as the base unit for mass products, `BAG` or
  `PC` for packaging products, and `HR` for the milling service. Every later
  unit assigned to the same product has the same measurement dimension as its
  base unit.
- `product_conversions.csv` bridges `BAG` (a count unit) to `KG` per product,
  for example `50` kg for a 50 kg rice bag and `25` kg for broken rice.
- Each file is idempotent on its natural key: unit/category/product/attribute
  code, party `external_ref`, product-unit pair, or product conversion unit
  pair. Re-importing reports existing records instead of creating duplicates.
- Party roles, contacts, and addresses are not part of the party import
  template and can be added in the UI after import.
