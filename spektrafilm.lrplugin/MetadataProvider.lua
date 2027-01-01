return {
    metadataFieldsForPhotos = {
        { id = 'sfFilm', title = 'spektrafilm film', dataType = 'string', readOnly = true,
          searchable = true, browsable = true },
        { id = 'sfSource', title = 'spektrafilm source', dataType = 'string', readOnly = true },
        -- No title: hidden from the Metadata panel, used by "Re-render".
        { id = 'sfParams', dataType = 'string' },
    },
    schemaVersion = 1,
}
