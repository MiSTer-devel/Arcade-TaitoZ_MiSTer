
#include "sim_core.h"
#include "sim_hierarchy.h"
#include "imgui_wrap.h"
#include "TaitoZ.h"
#include "TaitoZ___024root.h"
#include "sim_sdram.h"
#include "dis68k/dis68k.h"

static void DrawCpu(const char *name, uint32_t pc, uint32_t romBase)
{
    ImGui::LabelText(name, "%08X", pc);
    const uint8_t *rom = gSimCore.mSDRAM->mData + romBase + (pc & 0xffffff);
    Dis68k dis(rom, rom + 64, pc);
    char optxt[128];
    uint32_t addr;
    dis.disasm(&addr, optxt, sizeof(optxt));
    ImGui::TextUnformatted(optxt);
}

class M68000Window : public Window
{
  public:
    M68000Window() : Window("68000")
    {
    }

    void Init() {};

    void Draw()
    {
        DrawCpu("Main PC", G_TAITOZ_SIGNAL(m68000, excUnit, PcL) | (G_TAITOZ_SIGNAL(m68000, excUnit, PcH) << 16), CPU_ROM_SDR_BASE);
        DrawCpu("Sub PC", G_TAITOZ_SIGNAL(m68000_sub, excUnit, PcL) | (G_TAITOZ_SIGNAL(m68000_sub, excUnit, PcH) << 16), SUB_ROM_SDR_BASE);
    }
};

M68000Window s_M68000Window;
