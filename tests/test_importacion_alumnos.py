from io import BytesIO

from openpyxl import Workbook, load_workbook


def crear_excel(filas):
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.append([
        "Documento",
        "Nombre completo",
        "Categoría",
        "Fecha nacimiento",
        "Teléfono",
        "Nombre acudiente",
        "Teléfono acudiente",
    ])
    for fila in filas:
        worksheet.append(fila)
    archivo = BytesIO()
    workbook.save(archivo)
    archivo.seek(0)
    return archivo


def test_importa_excel_y_reporta_filas_duplicadas_o_invalidas(client, auth_headers):
    existente = client.post(
        "/alumnos/",
        json={"documento": "100", "nombre_completo": "Ya registrado", "categoria": "Juvenil"},
        headers=auth_headers,
    )
    assert existente.status_code == 201

    archivo = crear_excel([
        ["100", "Documento existente", "Juvenil", None, None, None, None],
        ["200", "María Vóley", "Juvenil", "12/05/2011", "3001234567", None, None],
        ["200", "Documento repetido en archivo", "Mayores", None, None, None, None],
        ["300", None, "Infantil", None, None, None, None],
        ["400", "Fecha inválida", "Infantil", 0, None, None, None],
    ])
    response = client.post(
        "/alumnos/importar-excel",
        files={"archivo": ("estudiantes.xlsx", archivo, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        headers=auth_headers,
    )

    assert response.status_code == 200
    assert response.json()["importados"] == 1
    assert response.json()["con_error"] == 4
    alumnos = client.get("/alumnos/", headers=auth_headers).json()
    assert [alumno["documento"] for alumno in alumnos] == ["100", "200"]
    assert next(alumno for alumno in alumnos if alumno["documento"] == "200")["fecha_nacimiento"] == "2011-05-12"


def test_descarga_plantilla_excel(client, auth_headers):
    response = client.get("/alumnos/plantilla-excel", headers=auth_headers)

    assert response.status_code == 200
    workbook = load_workbook(BytesIO(response.content), read_only=True)
    assert next(workbook.active.values)[0:3] == ("Documento", "Nombre completo", "Categoría")
    workbook.close()
