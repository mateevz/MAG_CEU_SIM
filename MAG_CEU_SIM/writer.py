from pathlib import Path
import pandas as pd


class SystemPlotDataWriter:
    """
    Zapisovalnik izbranih simulacijskih podatkov iz System.results_df.

    Namen:
    - vzame podatke, ki jih že rišejo plot funkcije
    - izbrane stolpce zapiše v .txt datoteko
    - format je tab-delimited, zato se lepo odpre v Excelu
    """

    PRESETS = {
        "razdelilnik": [
            "time",
            "T_supply_set",
            "T_supply_mix",
            "T_kaskade_out",
            "T_return",
            "control_mode",
        ],

        "temperature": [
            "time",
            "T_supply_set",
            "T_supply_mix",
            "T_supply_tank_top",
            "T_kaskade_out",
            "T_return",
            "T_bottom",
            "T_amb",
            "control_mode",
        ],

        "pretoki": [
            "time",
            "m_load",
            "m_tank",
            "m_kaskade",
            "m_source_total",
            "y_tank",
            "y2_cascade",
            "control_mode",
        ],

        "moci": [
            "time",
            "P_load_kW",
            "Q_delivered_kW",
            "Q_boiler_kW",
            "Q_cogen_kW",
            "Q_tank_kW",
            "Q_cascade_kW",
            "Q_total_kW",
            "control_mode",
        ],

        "regulacija": [
            "time",
            "T_supply_set",
            "T_supply_mix",
            "y_tank",
            "y2_cascade",
            "T_kaskade_out",
            "Q_tank_kW",
            "Q_cascade_kW",
            "Q_total_kW",
            "control_mode",
            "tank_enabled",
            "transfer_active",
        ],

        "vse_za_plote": [
            "time",
            "P_load_kW",
            "Q_delivered_kW",
            "Q_boiler_kW",
            "Q_cogen_kW",
            "T_amb",
            "T_supply_set",
            "T_supply_mix",
            "T_supply_tank_top",
            "T_return",
            "T_bottom",
            "dT_set",
            "m_load",
            "m_tank",
            "m_kaskade",
            "m_source_total",
            "y_tank",
            "y2_cascade",
            "tank_enabled",
            "mode",
            "branch",
            "control_mode",
            "T_kaskade_out",
            "T_source_out",
            "Q_tank_kW",
            "Q_cascade_kW",
            "Q_total_kW",
            "N_bt_in",
            "N_ts_in",
            "T_urnik",
            "target_fill",
            "layer_idx",
            "urnik_target_reached",
            "transfer_active",
        ],
    }

    RENAME_MAP = {
        "time": "time",
        "T_supply_set": "T_set_sim_C",
        "T_supply_mix": "T_razdelilnik_sim_C",
        "T_supply_tank_top": "T_vrh_zalogovnika_sim_C",
        "T_kaskade_out": "T_kaskade_out_sim_C",
        "T_return": "T_return_sim_C",
        "T_bottom": "T_dno_zalogovnika_sim_C",
        "T_amb": "T_amb_C",
        "P_load_kW": "P_load_kW",
        "Q_delivered_kW": "Q_delivered_kW",
        "Q_boiler_kW": "Q_boiler_kW",
        "Q_cogen_kW": "Q_cogen_kW",
        "Q_tank_kW": "Q_tank_kW",
        "Q_cascade_kW": "Q_cascade_kW",
        "Q_total_kW": "Q_total_kW",
        "m_load": "m_load_kg_s",
        "m_tank": "m_tank_kg_s",
        "m_kaskade": "m_kaskade_kg_s",
        "m_source_total": "m_source_total_kg_s",
        "y_tank": "y_tank",
        "y2_cascade": "y2_cascade",
    }

    def __init__(self, sim_or_df):
        """
        sim_or_df:
        - lahko je System objekt po sim.run()
        - lahko je direktno df_sim = sim.run()
        """

        if isinstance(sim_or_df, pd.DataFrame):
            self.df = sim_or_df.copy()
        else:
            if not hasattr(sim_or_df, "results_df"):
                raise RuntimeError("Najprej zaženi sim.run().")
            self.df = sim_or_df.results_df.copy()

        if "time" not in self.df.columns:
            raise RuntimeError("V results_df manjka stolpec 'time'.")

        self.df["time"] = pd.to_datetime(self.df["time"], errors="coerce")
        self.df = self.df.dropna(subset=["time"]).sort_values("time")

    def available_columns(self):
        """
        Izpiše vse stolpce, ki jih lahko izvoziš.
        """

        return list(self.df.columns)

    def available_presets(self):
        """
        Izpiše pripravljene skupine za izvoz.
        """

        return list(self.PRESETS.keys())

    def _select_columns(self, columns):
        missing = [col for col in columns if col not in self.df.columns]

        if missing:
            raise RuntimeError(
                "V results_df manjkajo stolpci:\n"
                + "\n".join(missing)
                + "\n\nRazpoložljivi stolpci so:\n"
                + "\n".join(self.available_columns())
            )

        return self.df[columns].copy()

    def export_columns(
        self,
        columns,
        out_path,
        rename=True,
        decimal_places=3,
        t_start=None,
        t_end=None,
    ):
        """
        Izvozi poljubne stolpce v .txt.

        columns:
            seznam stolpcev iz results_df

        out_path:
            pot do .txt datoteke

        rename:
            če je True, preimenuje stolpce v bolj jasna imena

        decimal_places:
            število decimalk za številske stolpce

        t_start, t_end:
            opcijski časovni filter
        """

        df_out = self._select_columns(columns)

        if t_start is not None:
            df_out = df_out[df_out["time"] >= pd.Timestamp(t_start)].copy()

        if t_end is not None:
            df_out = df_out[df_out["time"] < pd.Timestamp(t_end)].copy()

        if df_out.empty:
            raise RuntimeError("Po časovnem filtru ni ostalo nobenih podatkov.")

        numeric_cols = df_out.select_dtypes(include="number").columns

        if decimal_places is not None:
            df_out[numeric_cols] = df_out[numeric_cols].round(decimal_places)

        if rename:
            df_out = df_out.rename(
                columns={
                    col: self.RENAME_MAP.get(col, col)
                    for col in df_out.columns
                }
            )

        out_path = Path(out_path)

        df_out.to_csv(
            out_path,
            sep="\t",
            index=False,
            decimal=".",
            encoding="utf-8-sig",
            date_format="%Y-%m-%d %H:%M:%S",
        )

        print(f"[OK] Zapisano: {out_path.resolve()}")
        print(f"Število vrstic: {len(df_out)}")
        print(f"Število stolpcev: {len(df_out.columns)}")

        return df_out

    def export_preset(
        self,
        preset_name,
        out_path=None,
        rename=True,
        decimal_places=3,
        t_start=None,
        t_end=None,
    ):
        """
        Izvozi eno pripravljeno skupino.

        Primer:
        export_preset("razdelilnik")
        export_preset("moci")
        export_preset("vse_za_plote")
        """

        if preset_name not in self.PRESETS:
            raise RuntimeError(
                f"Neznan preset: {preset_name}\n"
                f"Možni preseti so:\n"
                + "\n".join(self.available_presets())
            )

        if out_path is None:
            out_path = f"sim_{preset_name}.txt"

        return self.export_columns(
            columns=self.PRESETS[preset_name],
            out_path=out_path,
            rename=rename,
            decimal_places=decimal_places,
            t_start=t_start,
            t_end=t_end,
        )

    def export_all_presets(
        self,
        out_dir="sim_export",
        rename=True,
        decimal_places=3,
        t_start=None,
        t_end=None,
    ):
        """
        Izvozi vse pripravljene skupine v ločene .txt datoteke.
        """

        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)

        exported = {}

        for preset_name in self.PRESETS:
            out_path = out_dir / f"sim_{preset_name}.txt"

            exported[preset_name] = self.export_preset(
                preset_name=preset_name,
                out_path=out_path,
                rename=rename,
                decimal_places=decimal_places,
                t_start=t_start,
                t_end=t_end,
            )

        return exported