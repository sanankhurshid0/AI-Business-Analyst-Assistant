import { ArrowLeft, ArrowRight } from 'lucide-react'
import { Link } from 'react-router-dom'
import { SamplePreview } from '@/components/schema/SamplePreview'
import { Badge } from '@/components/ui/badge'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import type { RelationshipInfo, TableInfo } from '@/types/api'

interface TableDetailsProps {
  table: TableInfo
  relationships: RelationshipInfo[]
  connectionId?: string
}

function joinLabel(columns: string[]): string {
  return columns.join(', ')
}

export function TableDetails({
  table,
  relationships,
  connectionId,
}: TableDetailsProps) {
  const foreignKeyColumns = new Set(table.foreign_keys.flatMap((fk) => fk.columns))
  const referencedBy = relationships.filter(
    (r) => r.to_table === table.name && r.from_table !== table.name,
  )

  return (
    <div className="flex flex-col gap-4">
      <div>
        <h2 className="font-mono text-lg font-semibold">{table.name}</h2>
        {table.description && <p className="text-sm text-muted-foreground">{table.description}</p>}
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Columns</CardTitle>
        </CardHeader>
        <CardContent>
          <Table aria-label={`Columns of ${table.name}`}>
            <TableHeader>
              <TableRow>
                <TableHead>Name</TableHead>
                <TableHead>Type</TableHead>
                <TableHead>Keys</TableHead>
                <TableHead>Description</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {table.columns.map((column) => (
                <TableRow key={column.name}>
                  <TableCell className="font-mono text-xs">{column.name}</TableCell>
                  <TableCell className="font-mono text-xs text-muted-foreground">
                    {column.type}
                    {!column.nullable && !column.primary_key && ' NOT NULL'}
                  </TableCell>
                  <TableCell>
                    <div className="flex gap-1">
                      {column.primary_key && <Badge variant="default">PK</Badge>}
                      {foreignKeyColumns.has(column.name) && <Badge variant="secondary">FK</Badge>}
                    </div>
                  </TableCell>
                  <TableCell className="text-xs text-muted-foreground">
                    {column.description ?? ''}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      {(table.foreign_keys.length > 0 || referencedBy.length > 0) && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Relationships</CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="flex flex-col gap-1 text-sm">
              {table.foreign_keys.map((fk) => (
                <li
                  key={`${fk.referred_table}-${joinLabel(fk.columns)}`}
                  className="flex items-center gap-2"
                >
                  <ArrowRight
                    className="size-4 text-muted-foreground"
                    aria-label="references"
                    role="img"
                  />
                  <span className="font-mono text-xs">{joinLabel(fk.columns)}</span>
                  <Link
                    to={`/schema/${fk.referred_table}`}
                    className="font-mono text-xs text-primary hover:underline"
                  >
                    {fk.referred_table}.{joinLabel(fk.referred_columns)}
                  </Link>
                </li>
              ))}
              {referencedBy.map((relationship) => (
                <li
                  key={`${relationship.from_table}-${joinLabel(relationship.from_columns)}`}
                  className="flex items-center gap-2"
                >
                  <ArrowLeft
                    className="size-4 text-muted-foreground"
                    aria-label="referenced by"
                    role="img"
                  />
                  <Link
                    to={`/schema/${relationship.from_table}`}
                    className="font-mono text-xs text-primary hover:underline"
                  >
                    {relationship.from_table}.{joinLabel(relationship.from_columns)}
                  </Link>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      )}

      {table.check_constraints.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Allowed values and rules</CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="flex flex-col gap-1">
              {table.check_constraints.map((check) => (
                <li key={check.name ?? check.expression} className="font-mono text-xs">
                  {check.expression}
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Sample rows</CardTitle>
        </CardHeader>
        <CardContent>
          <SamplePreview table={table.name} connectionId={connectionId} />
        </CardContent>
      </Card>
    </div>
  )
}
