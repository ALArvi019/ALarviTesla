package com.alarvi.alarvitesla.dominio

import com.alarvi.alarvitesla.red.Ajustes
import com.alarvi.alarvitesla.red.Estado
import com.alarvi.alarvitesla.red.json
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.LocalDateTime

class TextosTest {

    @Test
    fun haceCuentaBien() {
        val ahora = LocalDateTime.of(2026, 12, 9, 22, 0)
        assertEquals("ahora mismo", Textos.hace("2026-12-09T21:59:40", ahora))
        assertEquals("hace 15 min", Textos.hace("2026-12-09T21:45:00", ahora))
        assertEquals("hace 3 h", Textos.hace("2026-12-09T19:00:00", ahora))
        assertEquals("nunca", Textos.hace(null, ahora))
    }

    @Test
    fun duracion() {
        assertEquals("12 min", Textos.duracion("2026-12-09T21:00:00", "2026-12-09T21:12:30"))
        assertEquals("en curso", Textos.duracion("2026-12-09T21:00:00", null))
    }

    @Test
    fun centinela() {
        assertTrue(Textos.centinelaEncendido("Armed"))
        assertTrue(Textos.centinelaEncendido("Idle"))
        assertFalse(Textos.centinelaEncendido("Off"))
        assertFalse(Textos.centinelaEncendido(null))
    }

    @Test
    fun horas() {
        assertTrue(Textos.horaValida("07:30"))
        assertFalse(Textos.horaValida("7:30"))
        assertFalse(Textos.horaValida("24:00"))
    }

    @Test
    fun leeElJsonDelServidor() {
        val estado = json.decodeFromString(Estado.serializer(), """
            {"centinela":"Armed","cerrado":true,"bateria":81.5,"en_casa":false,"descuidos":["presion"],
             "ventanillas":{"FdWindow":"Closed","FpWindow":null},"tesla_vinculado":true,"campo_nuevo":1}
        """)
        assertEquals("Armed", estado.centinela)
        assertEquals(false, estado.enCasa)
        assertEquals(listOf("presion"), estado.descuidos)
        assertTrue(estado.teslaVinculado)

        val ajustes = json.decodeFromString(Ajustes.serializer(), """
            {"centinela_horario_activo":true,"centinela_horario":[{"dias":[4],"desde":"22:00","hasta":"08:00"}],
             "respuesta_auto":{"alarma":["luces"],"media":[],"solo_en_horario":true},
             "descuidos":{"presion_minima_bar":2.5},"informe_diario":{"activo":true,"hora":"08:30"},"resumen_ia":true}
        """)
        assertEquals(listOf(4), ajustes.centinelaHorario.first().dias)
        assertEquals(2.5, ajustes.descuidos.presionMinimaBar, 0.0)
        val vuelta = json.encodeToString(Ajustes.serializer(), ajustes)
        assertTrue(vuelta.contains("\"solo_en_horario\":true"))
        assertTrue(vuelta.contains("\"centinela_ubicacion_activo\":false"))
    }
}
