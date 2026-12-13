import {
  downloadPatientResult,
  downloadPhysicianResult,
  downloadRawData,
  uploadRawData,
} from './bioinformatics'
import { clearSession, saveSession } from './session'

describe('Bioinformatics file downloads', () => {
  const createObjectURL = vi.fn()
  const revokeObjectURL = vi.fn()
  const fetchMock = vi.fn()

  let downloadedFilename: string

  beforeEach(() => {
    vi.useFakeTimers()

    clearSession()

    saveSession({
      token: 'test-token',
      rol: 'bioinformatico',
      mustChangePassword: false,
    })

    downloadedFilename = ''

    createObjectURL.mockReset()
    createObjectURL.mockReturnValue('blob:test-file')

    revokeObjectURL.mockReset()
    fetchMock.mockReset()

    vi.stubGlobal('fetch', fetchMock)

    vi.stubGlobal(
      'URL',
      Object.assign(class extends URL {}, {
        createObjectURL,
        revokeObjectURL,
      }),
    )

    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (
      this: HTMLAnchorElement,
    ) {
      downloadedFilename = this.download
    })
  })

  afterEach(() => {
    vi.runOnlyPendingTimers()
    vi.useRealTimers()
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
    clearSession()
  })

  function mockDownload(contentDisposition: string | null) {
    const headers = new Headers({
      'Content-Type': 'application/octet-stream',
    })

    if (contentDisposition !== null) {
      headers.set('Content-Disposition', contentDisposition)
    }

    const blob = new Blob([new Uint8Array([0, 1, 2, 255])], {
      type: 'application/octet-stream',
    })

    fetchMock.mockResolvedValue({
      ok: true,
      headers,
      blob: async () => blob,
    })

    return blob
  }

  it.each([
    'report.pdf',
    'variants.vcf',
    'sequencing.fastq.gz',
    'results.xlsx',
    'archive.zip',
    'alignment.bam',
    'sample.fasta',
    'sample.unknownextension',
    'raw_data',
    'genetic report.pdf',
  ])('preserves the filename %s', async (filename) => {
    mockDownload(`attachment; filename="${filename}"`)

    await downloadRawData(20, 155)

    expect(downloadedFilename).toBe(filename)
  })

  it.each(['análisis genético.pdf', '遺伝子.fastq.gz', 'sample;report.pdf', 'sample"report.pdf'])(
    'decodes the UTF-8 filename %s',
    async (filename) => {
      mockDownload(
        `attachment; filename="fallback.bin"; filename*=UTF-8''${encodeURIComponent(filename)}`,
      )

      await downloadRawData(20, 155)

      expect(downloadedFilename).toBe(filename)
    },
  )

  it('prioritizes the encoded filename over the regular filename', async () => {
    mockDownload('attachment; filename="fallback.bin"; filename*=UTF-8\'\'original.fastq.gz')

    await downloadRawData(20, 155)

    expect(downloadedFilename).toBe('original.fastq.gz')
  })

  it('uses the regular filename when the encoded filename is invalid', async () => {
    mockDownload('attachment; filename="report.pdf"; filename*=UTF-8\'\'%ZZ')

    await downloadRawData(20, 155)

    expect(downloadedFilename).toBe('report.pdf')
  })

  it.each([
    null,
    '',
    'attachment',
    'attachment; filename=""',
    'attachment; filename="."',
    'attachment; filename=".."',
    "attachment; filename*=UTF-8''%ZZ",
  ])('uses the fallback filename for invalid metadata: %s', async (header) => {
    mockDownload(header)

    await downloadRawData(20, 155)

    expect(downloadedFilename).toBe('datos-crudos-estudio-155.bin')
  })

  it.each([
    ['../../report.pdf', 'report.pdf'],
    ['C:\\Users\\Test\\report.pdf', 'report.pdf'],
    ['folder/subfolder/report.pdf', 'report.pdf'],
    ['report\r\n.pdf', 'report.pdf'],
    ['report\u0000.pdf', 'report.pdf'],
  ])('sanitizes the filename %s', async (filename, expectedFilename) => {
    mockDownload(`attachment; filename*=UTF-8''${encodeURIComponent(filename)}`)

    await downloadRawData(20, 155)

    expect(downloadedFilename).toBe(expectedFilename)
  })

  it('sends the authentication token to the raw data endpoint', async () => {
    mockDownload('attachment; filename="report.pdf"')

    await downloadRawData(20, 155)

    expect(fetchMock).toHaveBeenCalledOnce()

    const [url, options] = fetchMock.mock.calls[0]

    expect(url).toContain('/bioinformatica/analyses/20/raw-data')
    expect(options.headers.get('Authorization')).toBe('Bearer test-token')
    expect(options.cache).toBe('no-store')
  })

  it('passes the original binary blob to the download mechanism', async () => {
    const blob = mockDownload('attachment; filename="sample.bam"')

    await downloadRawData(20, 155)

    expect(createObjectURL).toHaveBeenCalledWith(blob)
    expect(downloadedFilename).toBe('sample.bam')
  })

  it('revokes the object URL after downloading', async () => {
    mockDownload('attachment; filename="report.pdf"')

    await downloadRawData(20, 155)

    expect(revokeObjectURL).not.toHaveBeenCalled()

    vi.advanceTimersByTime(1000)

    expect(revokeObjectURL).toHaveBeenCalledWith('blob:test-file')
  })

  it('rejects empty files', async () => {
    fetchMock.mockResolvedValue({
      ok: true,
      headers: new Headers(),
      blob: async () => new Blob([]),
    })

    await expect(downloadRawData(20, 155)).rejects.toMatchObject({
      status: 502,
    })

    expect(createObjectURL).not.toHaveBeenCalled()
    expect(downloadedFilename).toBe('')
  })

  it('does not download without an authenticated session', async () => {
    clearSession()

    await expect(downloadRawData(20, 155)).rejects.toMatchObject({
      status: 401,
    })

    expect(fetchMock).not.toHaveBeenCalled()
    expect(createObjectURL).not.toHaveBeenCalled()
  })

  it('preserves the physician result PDF filename', async () => {
    mockDownload('attachment; filename="server-result.pdf"')

    await downloadPhysicianResult(155)

    expect(downloadedFilename).toBe('resultado-estudio-155.pdf')
  })

  it('preserves the patient result PDF filename', async () => {
    mockDownload('attachment; filename="server-result.pdf"')

    await downloadPatientResult(155)

    expect(downloadedFilename).toBe('resultado-estudio-155.pdf')
  })
})

describe('Bioinformatics raw data uploads', () => {
  beforeEach(() => {
    clearSession()

    saveSession({
      token: 'test-token',
      rol: 'administrativo_laboratorio',
      mustChangePassword: false,
    })
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    clearSession()
  })

  it.each([
    'report.pdf',
    'variants.vcf',
    'sequencing.fastq.gz',
    'sample.unknownextension',
    'raw_data',
    'análisis genético.pdf',
  ])('uploads the original file %s', async (filename) => {
    const file = new File([new Uint8Array([0, 1, 2, 255])], filename, {
      type: 'application/octet-stream',
    })

    const response = {
      id: 1,
      study_id: 155,
      file_path: 'studies/155/test-file',
      attached_by: 'test-user',
      created_at: '2026-12-12T12:00:00Z',
    }

    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => response,
    })

    vi.stubGlobal('fetch', fetchMock)

    const result = await uploadRawData(155, file)

    expect(result).toEqual(response)
    expect(fetchMock).toHaveBeenCalledOnce()

    const [url, options] = fetchMock.mock.calls[0]

    expect(url).toContain('/bioinformatica/studies/155/raw-data')
    expect(options.method).toBe('POST')
    expect(options.headers.get('Authorization')).toBe('Bearer test-token')
    expect(options.body).toBeInstanceOf(FormData)

    const uploadedFile = options.body.get('file') as File

    expect(uploadedFile.name).toBe(filename)
    expect(uploadedFile.type).toBe(file.type)
    expect(uploadedFile.size).toBe(file.size)
    expect(options.headers.has('Content-Type')).toBe(false)
  })
})
