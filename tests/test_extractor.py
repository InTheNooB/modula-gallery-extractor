from modula_gallery_extractor.extractor import extract_modula_image_urls_from_html


def test_extracts_data_full_images() -> None:
    html = """
    <div class="modula-items">
      <div class="modula-item">
        <img
          class="pic"
          data-full="https://example.com/wp-content/uploads/2021/09/DSC00556.jpg"
          src="https://example.com/wp-content/uploads/2021/09/DSC00556-200x300.jpg"
        />
      </div>
    </div>
    """
    items = extract_modula_image_urls_from_html(html)
    assert [i.url for i in items] == ["https://example.com/wp-content/uploads/2021/09/DSC00556.jpg"]


def test_deduplicates_urls() -> None:
    html = """
    <div class="modula-items">
      <img data-full="https://example.com/a.jpg" />
      <img data-full="https://example.com/a.jpg" />
    </div>
    """
    items = extract_modula_image_urls_from_html(html)
    assert len(items) == 1

