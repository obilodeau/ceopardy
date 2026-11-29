# To do in the next major release

Changes worth making that would break existing games, saved databases or
operator configs. Parked here until a major release makes them cheap.

## Configuration

- Identify the custom message entry with an explicit flag (`custom: true`)
  in `MESSAGES` rather than by matching the title against `"Custom"`. Renaming
  the entry currently loses the edit box. Changing the contract invalidates
  existing operator configs.

## API

- Let custom messages be multiline. `/message/show` renders
  `"<p>{0}</p>".format(text)`, so newlines collapse silently. Doing it properly
  means deciding whether host input is escaped -- today it is not, so a host
  can deliberately type HTML, and escaping takes that away.
